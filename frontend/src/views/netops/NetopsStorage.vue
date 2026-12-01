<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Coin /></el-icon></span>
          <h2>对象存储</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="status.status === 'ready' ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ status.status === 'ready' ? '就绪' : status.status === 'degraded' ? '降级' : '-' }}</div>
        <div class="stat-label">存储状态</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ status.counts.ready }}</div>
        <div class="stat-label">已就绪对象</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--warning': status.counts.pending > 0 }">
        <div class="stat-value">{{ status.counts.pending }}</div>
        <div class="stat-label">待上传</div>
      </div>
      <div class="audit-card audit-card--inline" :class="{ 'audit-card--danger': status.counts.error > 0 }">
        <div class="stat-value">{{ status.counts.error }}</div>
        <div class="stat-label">错误对象</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">存储 Provider</span>
          <span class="toolbar-desc">状态来自配置备份用途的存储绑定；S3 凭据与 Provider 配置由引擎读取，页面不展示密钥。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.status" @click="loadStatus">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
        </div>
      </div>

      <el-descriptions v-loading="loading.status" :column="3" border size="small">
        <el-descriptions-item label="后端">
          <el-tag size="small" :type="status.backend === 's3' ? 'success' : 'info'">{{ status.backend || '-' }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="Provider">{{ status.provider || '-' }}</el-descriptions-item>
        <el-descriptions-item label="配置来源">{{ status.configuration_source || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Endpoint">{{ status.endpoint || '-' }}</el-descriptions-item>
        <el-descriptions-item label="Bucket">{{ status.bucket || '-' }}</el-descriptions-item>
        <el-descriptions-item label="检查时间">{{ formatTime(status.checked_at) }}</el-descriptions-item>
        <el-descriptions-item label="健康信息" :span="3">
          <span>{{ status.health_message || '-' }}</span>
        </el-descriptions-item>
        <el-descriptions-item label="本地遗留对象" :span="3">
          待迁移 {{ status.counts.legacy }} 个，spool 文件 {{ status.counts.spool }} 个
        </el-descriptions-item>
      </el-descriptions>

      <div v-if="status.recent_errors.length" class="netops-storage-errors">
        <div class="netops-platform-section-head">
          <span class="title">最近存储错误</span>
        </div>
        <el-table :data="status.recent_errors" size="small">
          <el-table-column prop="kind" label="类型" width="90" />
          <el-table-column prop="id" label="对象" min-width="200" />
          <el-table-column prop="message" label="错误" min-width="260" />
          <el-table-column label="更新时间" min-width="160">
            <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
          </el-table-column>
        </el-table>
      </div>
    </div>

    <div v-if="canManage" class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Provider 配置</span>
          <span class="toolbar-desc">S3 凭据加密保存，接口只返回掩码；被对象引用的 Provider 不能修改连接参数或删除。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="providers.loading" @click="loadProviders">刷新</el-button>
          <el-button type="primary" @click="openProviderDialog()">新建 Provider</el-button>
        </div>
      </div>
      <el-table v-loading="providers.loading" :data="providers.items" size="small" empty-text="尚未配置数据库存储 Provider">
        <el-table-column label="名称" min-width="180">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">
                {{ row.name }}
                <el-tag v-if="row.is_default" size="small" type="success">默认</el-tag>
              </span>
              <span class="netops-device-sub">{{ row.id === 'environment' ? '环境变量内置' : row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="Endpoint / Bucket" min-width="240">
          <template #default="{ row }">
            <span>{{ row.endpoint_url }}</span>
            <span class="netops-device-sub">
              {{ row.backend === 'local' ? `本地目录 · ${row.bucket || 'local'}` : `${row.bucket} · ${row.region}` }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="后端 / 凭据" width="170">
          <template #default="{ row }">
            <el-tag size="small" :type="row.backend === 'local' ? 'info' : 'primary'">{{ row.backend || 's3' }}</el-tag>
            <span class="netops-device-sub">
              {{ row.backend === 'local' ? '无需访问密钥' : (row.has_secret_key ? 'Secret 已保存' : '无 Secret') }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="来源" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.source === 'environment' ? 'info' : 'primary'">
              {{ row.source === 'environment' ? '环境' : '数据库' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" :loading="providers.testingId === row.id" @click="testProvider(row)">测试</el-button>
            <el-button v-if="row.source !== 'environment'" link type="primary" size="small" @click="openProviderDialog(row)">编辑</el-button>
            <el-button v-if="row.source !== 'environment'" link type="danger" size="small" @click="removeProvider(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div v-if="canManage" class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">用途路由</span>
          <span class="toolbar-desc">配置备份与 PAM 录像分别选择默认、环境或指定 Provider；前缀必须是安全的相对路径。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="usages.loading" @click="loadUsages">刷新</el-button>
          <el-button type="primary" @click="openBulkUsageDialog">批量切换</el-button>
        </div>
      </div>
      <el-table v-loading="usages.loading" :data="usages.items" size="small" empty-text="没有可用的用途绑定">
        <el-table-column label="用途" width="150">
          <template #default="{ row }">{{ row.label || row.purpose }}</template>
        </el-table-column>
        <el-table-column label="路由" width="130">
          <template #default="{ row }">
            <el-tag size="small" :type="row.provider_mode === 'profile' ? 'primary' : 'info'">
              {{ modeLabel(row.provider_mode) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="生效 Provider" min-width="200">
          <template #default="{ row }">
            <span>{{ row.effective_provider_name || '-' }}</span>
            <span class="netops-device-sub">{{ row.effective_endpoint_url || '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="Bucket / 前缀" min-width="200">
          <template #default="{ row }">
            <span>{{ row.effective_bucket || '-' }}</span>
            <span class="netops-device-sub">{{ row.key_prefix || '（根目录）' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openUsageDialog(row)">编辑</el-button>
            <el-button link type="primary" size="small" :loading="usages.testingPurpose === row.purpose" @click="testUsage(row)">测试</el-button>
            <el-button link type="primary" size="small" @click="openAuditDialog(row)">盘点</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <div v-if="canManage" class="workbench-card release-content-card netops-storage-browser">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">对象浏览</span>
          <span class="toolbar-desc">支持 S3 兼容与本地文件系统 Provider；配置文件（.cfg / .cfg.gz / .cfg.enc）可查看内容。</span>
        </div>
      </div>

      <el-alert
        v-if="!['s3', 'local'].includes(status.backend)"
        type="info"
        :closable="false"
        show-icon
        title="当前存储后端未就绪，无法浏览对象；请先完成 Provider 与用途路由配置。"
      />

      <template v-else>
        <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
          <div class="workbench-toolbar-left">
            <el-input v-model="browser.prefix" clearable placeholder="对象前缀，如 configs/" style="width: 240px" @keyup.enter="resetBrowse" />
            <el-select v-model="browser.providerId" clearable placeholder="默认 Provider" style="width: 190px" @change="resetBrowse">
              <el-option v-for="item in providers.items" :key="item.id" :label="item.name" :value="item.id" />
            </el-select>
            <el-select v-model="browser.pageSize" style="width: 110px">
              <el-option label="50 条" :value="50" />
              <el-option label="100 条" :value="100" />
              <el-option label="200 条" :value="200" />
            </el-select>
            <el-button type="primary" :loading="browser.loading" @click="resetBrowse">浏览</el-button>
            <el-button :disabled="!browser.history.length" @click="prevPage">上一页</el-button>
            <el-button :disabled="!browser.nextToken" @click="nextPage">下一页</el-button>
            <el-button @click="openUploadDialog">上传对象</el-button>
          </div>
        </div>

        <div v-if="browser.folders.length" class="netops-storage-folders">
          <el-tag
            v-for="folder in browser.folders"
            :key="folder"
            size="small"
            effect="plain"
            class="netops-storage-folder"
            @click="enterFolder(folder)"
          >{{ folder }}</el-tag>
        </div>

        <el-table v-loading="browser.loading" :data="browser.items" size="small" empty-text="当前前缀下没有对象">
          <el-table-column label="对象" min-width="320">
            <template #default="{ row }">
              <span class="netops-storage-key" :title="row.object_key">{{ row.object_key }}</span>
            </template>
          </el-table-column>
          <el-table-column label="大小" width="110">
            <template #default="{ row }">{{ formatSize(row.size) }}</template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.last_modified) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="190" fixed="right">
            <template #default="{ row }">
              <template v-if="isConfigObject(row)">
                <el-button link type="primary" size="small" @click="viewObject(row)">查看</el-button>
                <el-button link type="primary" size="small" @click="downloadObject(row)">下载</el-button>
              </template>
              <el-button link type="danger" size="small" @click="removeObject(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>

        <div v-if="browser.truncated" class="netops-storage-more">当前页已截断，可继续翻页或缩小前缀。</div>
      </template>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">对象迁移</span>
          <span class="toolbar-desc">在 Provider 之间复制对象；默认跳过同名对象，可开启 SHA-256 校验，进度与不一致数量实时记录。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="migrations.loading" @click="loadMigrations">刷新</el-button>
          <el-button v-if="canManage" type="primary" @click="openMigrationDialog">新建迁移</el-button>
        </div>
      </div>
      <el-table v-loading="migrations.loading" :data="migrations.items" size="small" empty-text="暂无对象迁移任务">
        <el-table-column label="任务" min-width="200">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name || row.id }}</span>
              <span class="netops-device-sub">{{ row.source_provider_name }} → {{ row.target_provider_name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="前缀" min-width="150">
          <template #default="{ row }">{{ row.prefix || '/（全部）' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="migrationTag(row.status)">{{ migrationLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" min-width="200">
          <template #default="{ row }">
            <el-progress
              :percentage="migrationPercent(row)"
              :status="row.status === 'failed' ? 'exception' : (row.status === 'completed' ? 'success' : undefined)"
              :stroke-width="8"
            />
            <span class="netops-device-sub">
              已处理 {{ row.processed }}/{{ row.total_objects }}，复制 {{ row.copied }}，跳过 {{ row.skipped }}，失败 {{ row.failed }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="校验" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.verify" size="small" :type="row.verification_mismatches ? 'danger' : 'success'">
              {{ row.verification_mismatches ? `${row.verification_mismatches} 不一致` : '通过' }}
            </el-tag>
            <span v-else>未启用</span>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" min-width="160">
          <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openMigrationDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="usageDialog.visible" :title="`用途路由 · ${usageDialog.label || usageDialog.purpose}`" width="520px">
      <el-form label-width="120px">
        <el-form-item label="路由模式">
          <el-radio-group v-model="usageDialog.providerMode">
            <el-radio value="default">跟随默认 Provider</el-radio>
            <el-radio value="environment">环境变量 Provider</el-radio>
            <el-radio value="profile">指定 Provider</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="usageDialog.providerMode === 'profile'" label="Provider" required>
          <el-select v-model="usageDialog.providerId" style="width: 100%" placeholder="选择数据库 Provider">
            <el-option
              v-for="item in databaseProviders"
              :key="item.id"
              :label="item.name"
              :value="item.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="Bucket 覆盖">
          <el-input v-model="usageDialog.bucketOverride" maxlength="255" placeholder="可选；留空使用 Provider 的 Bucket" />
        </el-form-item>
        <el-form-item label="对象前缀">
          <el-input v-model="usageDialog.keyPrefix" maxlength="512" placeholder="可选，如 configs/prod" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="usageDialog.visible = false">取消</el-button>
        <el-button :loading="usageDialog.testing" @click="testUsageDraft">测试</el-button>
        <el-button type="primary" :loading="usageDialog.saving" @click="saveUsage">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="auditDialog.visible" :title="`历史对象盘点 · ${auditDialog.label || auditDialog.purpose}`" width="860px" destroy-on-close>
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-desc">只读核查当前路由：对象列表与业务表引用对账，列出孤儿、缺失、仍指向旧路由以及体积或 SHA-256 不一致的记录。</span>
        </div>
        <div class="workbench-card-actions">
          <el-switch v-model="auditDialog.verifySha256" active-text="复核 SHA-256" @change="runAudit" />
          <el-button type="primary" :loading="auditDialog.loading" @click="runAudit">重新盘点</el-button>
        </div>
      </div>
      <div v-if="auditDialog.result" class="audit-summary">
        <el-tag type="info">{{ auditDialog.result.route?.provider_name || '-' }} · {{ auditDialog.result.route?.bucket || '无 Bucket' }} · {{ auditDialog.result.route?.key_prefix || '根目录' }}</el-tag>
        <el-tag type="success">匹配 {{ auditDialog.result.summary?.matched || 0 }}</el-tag>
        <el-tag :type="auditDialog.result.summary?.orphan ? 'warning' : 'info'">孤儿 {{ auditDialog.result.summary?.orphan || 0 }}</el-tag>
        <el-tag :type="auditDialog.result.summary?.missing ? 'danger' : 'info'">缺失 {{ auditDialog.result.summary?.missing || 0 }}</el-tag>
        <el-tag :type="auditDialog.result.summary?.stale_route ? 'warning' : 'info'">旧路由 {{ auditDialog.result.summary?.stale_route || 0 }}</el-tag>
        <el-tag :type="auditDialog.result.summary?.size_mismatch ? 'danger' : 'info'">体积 {{ auditDialog.result.summary?.size_mismatch || 0 }}</el-tag>
        <el-tag v-if="auditDialog.result.verify_sha256" :type="auditDialog.result.summary?.sha256_mismatch ? 'danger' : 'info'">
          摘要 {{ auditDialog.result.summary?.sha256_mismatch || 0 }}
        </el-tag>
        <el-tag type="info">对象 {{ auditDialog.result.summary?.objects || 0 }} / 引用 {{ auditDialog.result.summary?.references || 0 }}</el-tag>
      </div>
      <el-alert
        v-if="auditDialog.result?.objects_truncated || auditDialog.result?.references_truncated"
        type="warning"
        :closable="false"
        show-icon
        title="对象或引用超过单次盘点上限，结果只覆盖已读取部分；请缩小前缀后重试。"
      />
      <el-table v-loading="auditDialog.loading" :data="auditDialog.result?.issues || []" size="small" empty-text="未发现异常，对象与引用一致">
        <el-table-column label="类型" width="120">
          <template #default="{ row }">
            <el-tag size="small" :type="auditKindType(row.kind)">{{ auditKindLabel(row.kind) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="对象键" min-width="320" show-overflow-tooltip>
          <template #default="{ row }">{{ row.object_key }}</template>
        </el-table-column>
        <el-table-column label="说明" min-width="260" show-overflow-tooltip>
          <template #default="{ row }">{{ row.detail || '-' }}</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="auditDialog.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="bulkUsageDialog.visible" title="批量切换用途路由" width="600px">
      <el-form label-width="120px">
        <el-form-item label="用途" required>
          <el-checkbox-group v-model="bulkUsageDialog.purposes">
            <el-checkbox v-for="item in usages.items" :key="item.purpose" :value="item.purpose">
              {{ item.label || item.purpose }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="路由模式">
          <el-radio-group v-model="bulkUsageDialog.providerMode">
            <el-radio value="default">跟随默认 Provider</el-radio>
            <el-radio value="environment">环境变量 Provider</el-radio>
            <el-radio value="profile">指定 Provider</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="bulkUsageDialog.providerMode === 'profile'" label="Provider" required>
          <el-select v-model="bulkUsageDialog.providerId" style="width: 100%" placeholder="选择数据库 Provider">
            <el-option v-for="item in databaseProviders" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="Bucket 覆盖">
          <el-input v-model="bulkUsageDialog.bucketOverride" maxlength="255" placeholder="可选；留空使用 Provider 的 Bucket" />
        </el-form-item>
        <el-form-item label="对象前缀">
          <el-input v-model="bulkUsageDialog.keyPrefix" maxlength="512" placeholder="可选，如 configs/prod" />
        </el-form-item>
        <el-form-item label="切换后迁移">
          <el-switch v-model="bulkUsageDialog.migrate" />
          <span class="netops-form-hint">按用途从旧 Provider 与旧前缀迁移到新路由，单次最多 1000 个对象。</span>
        </el-form-item>
        <template v-if="bulkUsageDialog.migrate">
          <el-form-item label="覆盖同名对象">
            <el-switch v-model="bulkUsageDialog.overwrite" />
          </el-form-item>
          <el-form-item label="校验 SHA-256">
            <el-switch v-model="bulkUsageDialog.verify" />
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="bulkUsageDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="bulkUsageDialog.saving" @click="saveBulkUsage">切换</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="providerDialog.visible" :title="providerDialog.id ? '编辑存储 Provider' : '新建存储 Provider'" width="620px">
      <el-form label-width="120px">
        <el-form-item label="名称" required>
          <el-input v-model="providerDialog.name" maxlength="128" placeholder="例如 prod-minio" />
        </el-form-item>
        <el-form-item label="后端">
          <el-radio-group v-model="providerDialog.backend" :disabled="Boolean(providerDialog.id)">
            <el-radio value="s3">S3 兼容</el-radio>
            <el-radio value="local">本地文件系统</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="providerDialog.backend === 'local' ? '根目录' : 'Endpoint'" required>
          <el-input
            v-model="providerDialog.endpointUrl"
            maxlength="2048"
            :placeholder="providerDialog.backend === 'local' ? '/data/netops-blob（绝对路径，目录需存在）' : 'https://s3.example.com'"
          />
        </el-form-item>
        <el-form-item label="Bucket">
          <el-input v-model="providerDialog.bucket" maxlength="255" :required="providerDialog.backend === 's3'" :placeholder="providerDialog.backend === 'local' ? '留空使用 local' : 'netops-backup'" />
        </el-form-item>
        <template v-if="providerDialog.backend === 's3'">
          <el-form-item label="Region">
            <el-input v-model="providerDialog.region" maxlength="128" placeholder="us-east-1" />
          </el-form-item>
          <el-form-item label="Access Key">
            <el-input v-model="providerDialog.accessKey" maxlength="512" autocomplete="off" :placeholder="providerDialog.id ? '留空保持原凭据' : '必填'" />
          </el-form-item>
          <el-form-item label="Secret Key">
            <el-input v-model="providerDialog.secretKey" type="password" show-password autocomplete="new-password" :placeholder="providerDialog.id ? '留空保持原凭据' : '必填'" />
          </el-form-item>
          <el-form-item label="选项">
            <el-checkbox v-model="providerDialog.forcePathStyle">Path-style 访问</el-checkbox>
            <el-checkbox v-model="providerDialog.verifyTls">校验 TLS</el-checkbox>
            <el-checkbox v-model="providerDialog.isDefault">设为默认</el-checkbox>
          </el-form-item>
        </template>
        <el-form-item v-else label="选项">
          <el-checkbox v-model="providerDialog.isDefault">设为默认</el-checkbox>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="providerDialog.notes" type="textarea" :rows="2" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="providerDialog.visible = false">取消</el-button>
        <el-button :loading="providerDialog.testing" @click="testProviderDraft">测试连接</el-button>
        <el-button type="primary" :loading="providerDialog.saving" @click="saveProvider">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="migrationDialog.visible" title="新建对象迁移" width="560px">
      <el-form label-width="110px">
        <el-form-item label="任务名称">
          <el-input v-model="migrationDialog.name" maxlength="128" placeholder="留空自动生成" />
        </el-form-item>
        <el-form-item label="源 Provider" required>
          <el-select v-model="migrationDialog.sourceProviderId" style="width: 100%" placeholder="选择源 Provider">
            <el-option v-for="item in databaseProviders" :key="item.id" :label="`${item.name}（${item.backend}）`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标 Provider" required>
          <el-select v-model="migrationDialog.targetProviderId" style="width: 100%" placeholder="选择目标 Provider">
            <el-option v-for="item in databaseProviders" :key="item.id" :label="`${item.name}（${item.backend}）`" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="源前缀">
          <el-input v-model="migrationDialog.prefix" maxlength="512" placeholder="可选，如 configs/prod" />
        </el-form-item>
        <el-form-item label="目标前缀">
          <el-input v-model="migrationDialog.targetPrefix" maxlength="512" placeholder="留空沿用源前缀" />
        </el-form-item>
        <el-form-item label="选项">
          <el-checkbox v-model="migrationDialog.overwrite">覆盖目标同名对象</el-checkbox>
          <el-checkbox v-model="migrationDialog.verify">复制后校验 SHA-256</el-checkbox>
        </el-form-item>
        <el-form-item label="限制">
          <span class="netops-device-sub">单次最多 1000 个对象；迁移在后台执行，可在列表中查看进度。</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="migrationDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="migrationDialog.saving" @click="saveMigration">开始迁移</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="migrationDetail.visible" title="对象迁移详情" width="620px">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="任务">{{ migrationDetail.item.name || migrationDetail.item.id }}</el-descriptions-item>
        <el-descriptions-item label="状态">
          <el-tag size="small" :type="migrationTag(migrationDetail.item.status)">{{ migrationLabel(migrationDetail.item.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="源">{{ migrationDetail.item.source_provider_name }}</el-descriptions-item>
        <el-descriptions-item label="目标">{{ migrationDetail.item.target_provider_name }}</el-descriptions-item>
        <el-descriptions-item label="前缀">{{ migrationDetail.item.prefix || '/（全部）' }}</el-descriptions-item>
        <el-descriptions-item label="目标前缀">{{ migrationDetail.item.target_prefix || migrationDetail.item.prefix || '/' }}</el-descriptions-item>
        <el-descriptions-item label="对象">{{ migrationDetail.item.processed }}/{{ migrationDetail.item.total_objects }}</el-descriptions-item>
        <el-descriptions-item label="复制 / 跳过 / 失败">
          {{ migrationDetail.item.copied }} / {{ migrationDetail.item.skipped }} / {{ migrationDetail.item.failed }}
        </el-descriptions-item>
        <el-descriptions-item label="字节">{{ formatSize(migrationDetail.item.copied_bytes) }} / {{ formatSize(migrationDetail.item.total_bytes) }}</el-descriptions-item>
        <el-descriptions-item label="校验">
          {{ migrationDetail.item.verify ? (migrationDetail.item.verification_mismatches ? `${migrationDetail.item.verification_mismatches} 个不一致` : '通过') : '未启用' }}
        </el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ formatTime(migrationDetail.item.started_at) }}</el-descriptions-item>
        <el-descriptions-item label="结束时间">{{ formatTime(migrationDetail.item.finished_at) }}</el-descriptions-item>
        <el-descriptions-item label="最近对象" :span="2">{{ migrationDetail.item.last_object || '-' }}</el-descriptions-item>
        <el-descriptions-item label="错误" :span="2">{{ migrationDetail.item.error || '-' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="migrationDetail.visible = false">关闭</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="uploadDialog.visible" title="上传对象" width="520px">
      <el-form label-width="90px">
        <el-form-item label="Provider">
          <el-select v-model="uploadDialog.providerId" clearable placeholder="默认 Provider" style="width: 100%">
            <el-option v-for="item in providers.items" :key="item.id" :label="item.name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            :on-change="onUploadChange"
            :on-remove="onUploadRemove"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">对象键取文件名；同名对象会被覆盖，单文件不超过 100 MB。</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="前缀">
          <el-input v-model="uploadDialog.prefix" clearable placeholder="可选；当前为浏览器前缀" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="uploadDialog.uploading" :disabled="!uploadDialog.file" @click="submitUpload">上传</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="contentDialog.visible" :title="contentDialog.title" width="72%">
      <div v-loading="contentDialog.loading">
        <pre class="netops-storage-content">{{ contentDialog.content }}</pre>
      </div>
      <template #footer>
        <el-button @click="contentDialog.visible = false">关闭</el-button>
        <el-button :disabled="!contentDialog.content" @click="copyContent">复制</el-button>
        <el-button type="primary" :disabled="!contentDialog.content" @click="downloadContent">下载</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Coin, RefreshRight } from '@element-plus/icons-vue'
import {
  auditStorageUsage,
  bulkUpdateStorageUsages,
  createStorageMigration,
  createStorageProvider,
  deleteStorageObject,
  deleteStorageProvider,
  getStorageMigration,
  getStorageObjectContent,
  getStorageStatus,
  listStorageMigrations,
  listStorageObjects,
  listStorageProviders,
  listStorageUsages,
  testSavedStorageProvider,
  testStorageProvider,
  testStorageUsage,
  updateStorageProvider,
  updateStorageUsage,
  uploadStorageObject,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.storage.manage'))

const loading = reactive({ status: false })
const status = reactive({
  backend: '',
  provider: '',
  endpoint: '',
  bucket: '',
  status: '',
  health_message: '',
  configuration_source: '',
  effective_default_id: '',
  checked_at: '',
  counts: { ready: 0, pending: 0, error: 0, legacy: 0, spool: 0 },
  recent_errors: [],
})
const browser = reactive({
  prefix: '',
  providerId: '',
  pageSize: 100,
  items: [],
  folders: [],
  nextToken: '',
  history: [],
  truncated: false,
  loading: false,
})
const providers = reactive({ items: [], loading: false, testingId: '' })
const providerDialog = reactive({
  visible: false,
  saving: false,
  testing: false,
  id: '',
  name: '',
  backend: 's3',
  endpointUrl: '',
  bucket: '',
  region: 'us-east-1',
  accessKey: '',
  secretKey: '',
  forcePathStyle: true,
  verifyTls: true,
  isDefault: false,
  notes: '',
})
const uploadDialog = reactive({
  visible: false,
  uploading: false,
  providerId: '',
  prefix: '',
  file: null,
})
const usages = reactive({ items: [], loading: false, testingPurpose: '' })
const usageDialog = reactive({
  visible: false,
  saving: false,
  testing: false,
  purpose: '',
  label: '',
  providerMode: 'default',
  providerId: '',
  bucketOverride: '',
  keyPrefix: '',
})
const auditDialog = reactive({
  visible: false,
  loading: false,
  purpose: '',
  label: '',
  verifySha256: false,
  result: null,
})
const bulkUsageDialog = reactive({
  visible: false,
  saving: false,
  purposes: [],
  providerMode: 'default',
  providerId: '',
  bucketOverride: '',
  keyPrefix: '',
  migrate: true,
  overwrite: false,
  verify: true,
})
const databaseProviders = computed(() => providers.items.filter((item) => item.source !== 'environment'))
const uploadRef = ref(null)
const contentDialog = reactive({
  visible: false,
  loading: false,
  title: '配置文件',
  filename: 'config_snapshot.cfg',
  content: '',
})

const migrations = reactive({ items: [], loading: false })
const migrationDialog = reactive({
  visible: false,
  saving: false,
  name: '',
  sourceProviderId: '',
  targetProviderId: '',
  prefix: '',
  targetPrefix: '',
  overwrite: false,
  verify: true,
})
const migrationDetail = reactive({
  visible: false,
  item: {
    id: '',
    name: '',
    status: '',
    source_provider_name: '',
    target_provider_name: '',
    prefix: '',
    target_prefix: '',
    processed: 0,
    total_objects: 0,
    copied: 0,
    skipped: 0,
    failed: 0,
    verification_mismatches: 0,
    copied_bytes: 0,
    total_bytes: 0,
    verify: true,
    last_object: '',
    error: '',
    started_at: '',
    finished_at: '',
  },
})
let migrationTimer = null

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}
function formatSize(value) {
  const size = Number(value || 0)
  if (size >= 1024 * 1024 * 1024) return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(2)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}

function isConfigObject(row) {
  return /\.cfg(?:\.(?:gz|enc))?$/i.test(String(row?.object_key || ''))
}

async function loadProviders() {
  if (!canManage.value) return
  providers.loading = true
  try {
    const data = await listStorageProviders()
    providers.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    providers.items = []
  } finally {
    providers.loading = false
  }
}

function modeLabel(value) {
  return { default: '跟随默认', environment: '环境变量', profile: '指定 Provider' }[value] || value || '-'
}

async function loadUsages() {
  if (!canManage.value) return
  usages.loading = true
  try {
    const data = await listStorageUsages()
    usages.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    usages.items = []
  } finally {
    usages.loading = false
  }
}

function openUsageDialog(row) {
  Object.assign(usageDialog, {
    visible: true,
    saving: false,
    testing: false,
    purpose: row.purpose,
    label: row.label || row.purpose,
    providerMode: row.provider_mode || 'default',
    providerId: row.provider_id || '',
    bucketOverride: row.bucket_override || '',
    keyPrefix: row.key_prefix || '',
  })
  loadProviders()
}

function usagePayload() {
  return {
    provider_mode: usageDialog.providerMode,
    provider_id: usageDialog.providerMode === 'profile' ? usageDialog.providerId : undefined,
    bucket_override: usageDialog.bucketOverride.trim() || undefined,
    key_prefix: usageDialog.keyPrefix.trim(),
  }
}

async function testUsageDraft() {
  usageDialog.testing = true
  try {
    const result = await testStorageUsage(usageDialog.purpose, usagePayload())
    if (result?.ok) ElMessage.success(result.message || '存储检查通过')
    else ElMessage.warning(result?.message || '存储检查未通过')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usageDialog.testing = false
  }
}

async function testUsage(row) {
  usages.testingPurpose = row.purpose
  try {
    const result = await testStorageUsage(row.purpose, {
      provider_mode: row.provider_mode,
      provider_id: row.provider_id || undefined,
      bucket_override: row.bucket_override || undefined,
      key_prefix: row.key_prefix || '',
    })
    if (result?.ok) ElMessage.success(result.message || '存储检查通过')
    else ElMessage.warning(result?.message || '存储检查未通过')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usages.testingPurpose = ''
  }
}

const AUDIT_KIND_META = {
  orphan: { label: '孤儿对象', type: 'warning' },
  missing: { label: '缺失对象', type: 'danger' },
  stale_route: { label: '旧路由引用', type: 'warning' },
  size_mismatch: { label: '体积不一致', type: 'danger' },
  sha256_mismatch: { label: '摘要不一致', type: 'danger' },
  read_error: { label: '读取失败', type: 'danger' },
}

function auditKindLabel(kind) {
  return AUDIT_KIND_META[kind]?.label || kind || '-'
}

function auditKindType(kind) {
  return AUDIT_KIND_META[kind]?.type || 'info'
}

async function openAuditDialog(row) {
  Object.assign(auditDialog, {
    visible: true,
    loading: false,
    purpose: row.purpose,
    label: row.label || row.purpose,
    verifySha256: false,
    result: null,
  })
  await runAudit()
}

async function runAudit() {
  if (!auditDialog.purpose) return
  auditDialog.loading = true
  try {
    auditDialog.result = await auditStorageUsage(auditDialog.purpose, {
      verify_sha256: auditDialog.verifySha256,
    })
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    auditDialog.loading = false
  }
}

async function saveUsage() {
  if (usageDialog.providerMode === 'profile' && !usageDialog.providerId) {
    ElMessage.warning('请选择 Provider')
    return
  }
  usageDialog.saving = true
  try {
    await updateStorageUsage(usageDialog.purpose, usagePayload())
    usageDialog.visible = false
    ElMessage.success('用途路由已保存')
    await loadUsages()
    await loadStatus()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    usageDialog.saving = false
  }
}

function openBulkUsageDialog() {
  Object.assign(bulkUsageDialog, {
    visible: true,
    saving: false,
    purposes: usages.items.map((item) => item.purpose),
    providerMode: 'default',
    providerId: '',
    bucketOverride: '',
    keyPrefix: '',
    migrate: true,
    overwrite: false,
    verify: true,
  })
  loadProviders()
}

async function saveBulkUsage() {
  if (!bulkUsageDialog.purposes.length) {
    ElMessage.warning('请选择要切换的用途')
    return
  }
  if (bulkUsageDialog.providerMode === 'profile' && !bulkUsageDialog.providerId) {
    ElMessage.warning('请选择 Provider')
    return
  }
  bulkUsageDialog.saving = true
  try {
    const payload = await bulkUpdateStorageUsages({
      purposes: bulkUsageDialog.purposes,
      provider_mode: bulkUsageDialog.providerMode,
      provider_id: bulkUsageDialog.providerMode === 'profile'
        ? bulkUsageDialog.providerId
        : undefined,
      bucket_override: bulkUsageDialog.bucketOverride.trim() || undefined,
      key_prefix: bulkUsageDialog.keyPrefix.trim(),
      migrate: bulkUsageDialog.migrate,
      overwrite: bulkUsageDialog.overwrite,
      verify: bulkUsageDialog.verify,
    })
    bulkUsageDialog.visible = false
    ElMessage.success(
      `已切换 ${payload?.updated || 0} 个用途，创建 ${payload?.migrations_created || 0} 个迁移任务`,
    )
    const errors = (payload?.items || []).filter((item) => item.error)
    if (errors.length) {
      ElMessageBox.alert(
        errors.map((item) => `${item.purpose}：${item.error}`).join('\n'),
        '部分用途未能创建迁移任务',
        { type: 'warning', confirmButtonText: '知道了' },
      )
    }
    await loadUsages()
    await loadStatus()
    if (payload?.migrations_created) await loadMigrations()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    bulkUsageDialog.saving = false
  }
}

function providerPayload() {
  const backend = providerDialog.backend || 's3'
  const payload = {
    name: providerDialog.name.trim(),
    backend,
    endpoint_url: providerDialog.endpointUrl.trim(),
    bucket: providerDialog.bucket.trim() || (backend === 'local' ? 'local' : ''),
    is_default: providerDialog.isDefault,
    notes: providerDialog.notes.trim(),
  }
  if (backend === 'local') return payload
  Object.assign(payload, {
    region: providerDialog.region.trim() || 'us-east-1',
    force_path_style: providerDialog.forcePathStyle,
    verify_tls: providerDialog.verifyTls,
  })
  if (providerDialog.accessKey.trim()) payload.access_key_id = providerDialog.accessKey.trim()
  if (providerDialog.secretKey.trim()) payload.secret_access_key = providerDialog.secretKey.trim()
  return payload
}

function providerFormReady(payload, { requireCredentials = false } = {}) {
  if (!payload.name || !payload.endpoint_url) {
    ElMessage.warning('请填写名称与 Endpoint / 根目录')
    return false
  }
  if (payload.backend === 's3' && !payload.bucket) {
    ElMessage.warning('S3 Provider 必须填写 Bucket')
    return false
  }
  if (requireCredentials && payload.backend === 's3'
    && (!payload.access_key_id || !payload.secret_access_key)) {
    ElMessage.warning('新建 S3 Provider 必须填写 Access Key 与 Secret Key')
    return false
  }
  return true
}

function openProviderDialog(row = null) {
  Object.assign(providerDialog, {
    visible: true,
    saving: false,
    testing: false,
    id: row?.id || '',
    name: row?.name || '',
    backend: row?.backend || 's3',
    endpointUrl: row?.endpoint_url || '',
    bucket: row?.bucket || '',
    region: row?.region || 'us-east-1',
    accessKey: '',
    secretKey: '',
    forcePathStyle: row ? Boolean(row.force_path_style) : true,
    verifyTls: row ? Boolean(row.verify_tls) : true,
    isDefault: row ? Boolean(row.is_default) : false,
    notes: row?.notes || '',
  })
}

async function testProviderDraft() {
  const payload = providerPayload()
  if (!providerFormReady(payload)) return
  providerDialog.testing = true
  try {
    const result = providerDialog.id && !payload.access_key_id && !payload.secret_access_key
      ? await testSavedStorageProvider(providerDialog.id)
      : await testStorageProvider(payload)
    if (result?.ok) ElMessage.success(result.message || '连接正常')
    else ElMessage.warning(result?.message || '连接不可用')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providerDialog.testing = false
  }
}

async function saveProvider() {
  const payload = providerPayload()
  if (!providerFormReady(payload, { requireCredentials: !providerDialog.id })) return
  providerDialog.saving = true
  try {
    if (providerDialog.id) await updateStorageProvider(providerDialog.id, payload)
    else await createStorageProvider(payload)
    providerDialog.visible = false
    ElMessage.success('存储 Provider 已保存')
    await Promise.all([loadProviders(), loadStatus()])
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providerDialog.saving = false
  }
}

async function testProvider(row) {
  providers.testingId = row.id
  try {
    const result = await testSavedStorageProvider(row.id)
    if (result?.ok) ElMessage.success(result.message || '连接正常')
    else ElMessage.warning(result?.message || '连接不可用')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    providers.testingId = ''
  }
}

async function removeProvider(row) {
  try {
    await ElMessageBox.confirm(`确定删除存储 Provider「${row.name}」？`, '删除 Provider', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteStorageProvider(row.id)
    ElMessage.success('已删除')
    await Promise.all([loadProviders(), loadStatus()])
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

function openUploadDialog() {
  uploadDialog.visible = true
  uploadDialog.uploading = false
  uploadDialog.providerId = browser.providerId
  uploadDialog.prefix = browser.prefix
  uploadDialog.file = null
  if (uploadRef.value) uploadRef.value.clearFiles()
}

function onUploadChange(file) {
  uploadDialog.file = file?.raw || null
}

function onUploadRemove() {
  uploadDialog.file = null
}

async function submitUpload() {
  if (!uploadDialog.file) {
    ElMessage.warning('请选择要上传的文件')
    return
  }
  const form = new FormData()
  form.append('file', uploadDialog.file)
  if (uploadDialog.providerId) form.append('provider_id', uploadDialog.providerId)
  const prefix = uploadDialog.prefix.trim().replace(/\/+$/, '')
  if (prefix) form.append('object_key', `${prefix}/${uploadDialog.file.name}`)
  uploadDialog.uploading = true
  try {
    const result = await uploadStorageObject(form)
    ElMessage.success(result?.overwritten ? '上传完成，已覆盖同名对象' : '上传完成')
    uploadDialog.visible = false
    resetBrowse()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    uploadDialog.uploading = false
  }
}

async function removeObject(row) {
  try {
    await ElMessageBox.confirm(`确定删除对象 ${row.object_key}？此操作不可恢复。`, '删除对象', { type: 'warning' })
  } catch (error) {
    return
  }
  try {
    await deleteStorageObject({
      provider_id: browser.providerId || undefined,
      object_key: row.object_key,
    })
    ElMessage.success('对象已删除')
    loadObjects('')
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}

async function loadStatus() {
  loading.status = true
  try {
    const data = await getStorageStatus()
    Object.assign(status, {
      backend: data?.backend || '',
      provider: data?.provider || '',
      endpoint: data?.endpoint || '',
      bucket: data?.bucket || '',
      status: data?.status || '',
      health_message: data?.health_message || '',
      configuration_source: data?.configuration_source || '',
      effective_default_id: data?.effective_default_id || '',
      checked_at: data?.checked_at || '',
      counts: { ready: 0, pending: 0, error: 0, legacy: 0, spool: 0, ...(data?.counts || {}) },
      recent_errors: Array.isArray(data?.recent_errors) ? data.recent_errors : [],
    })
    if (canManage.value && ['s3', 'local'].includes(status.backend)) await loadObjects('')
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    loading.status = false
  }
}

async function loadObjects(token) {
  browser.loading = true
  try {
    const params = {
      prefix: browser.prefix.trim(),
      delimiter: '/',
      page_size: browser.pageSize,
    }
    if (browser.providerId) params.provider_id = browser.providerId
    if (token) params.continuation_token = token
    const data = await listStorageObjects(params)
    browser.items = Array.isArray(data?.items) ? data.items : []
    browser.folders = Array.isArray(data?.folders) ? data.folders : []
    browser.nextToken = data?.next_continuation_token || ''
    browser.truncated = Boolean(data?.is_truncated)
  } catch (error) {
    browser.items = []
    browser.folders = []
    browser.nextToken = ''
    browser.truncated = false
  } finally {
    browser.loading = false
  }
}

function resetBrowse() {
  browser.history = []
  loadObjects('')
}
function nextPage() {
  if (!browser.nextToken) return
  browser.history.push(browser.nextToken)
  loadObjects(browser.nextToken)
}
function prevPage() {
  browser.history.pop()
  const token = browser.history[browser.history.length - 1] || ''
  loadObjects(token)
}
function enterFolder(folder) {
  browser.prefix = folder
  resetBrowse()
}

async function fetchContent(row) {
  const params = { object_key: row.object_key }
  const providerId = browser.providerId || status.effective_default_id
  if (providerId) params.provider_id = providerId
  return getStorageObjectContent(params)
}

async function viewObject(row) {
  contentDialog.visible = true
  contentDialog.loading = true
  contentDialog.title = row.object_key
  contentDialog.filename = String(row.object_key.split('/').pop() || 'config_snapshot.cfg')
  contentDialog.content = ''
  try {
    contentDialog.content = await fetchContent(row)
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    contentDialog.loading = false
  }
}

async function downloadObject(row) {
  try {
    const content = await fetchContent(row)
    saveText(content, String(row.object_key.split('/').pop() || 'config_snapshot.cfg'))
  } catch (error) {
    // 错误提示由请求层统一处理
  }
}
function downloadContent() {
  saveText(contentDialog.content, contentDialog.filename)
}
function saveText(content, filename) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
async function copyContent() {
  try {
    await navigator.clipboard.writeText(contentDialog.content)
    ElMessage.success('已复制')
  } catch (error) {
    ElMessage.warning('浏览器不允许复制，请手动选择文本')
  }
}

function migrationLabel(value) {
  return { pending: '排队中', running: '执行中', completed: '已完成', failed: '失败', cancelled: '已取消' }[value] || value || '-'
}
function migrationTag(value) {
  return { pending: 'info', running: 'warning', completed: 'success', failed: 'danger', cancelled: 'info' }[value] || 'info'
}
function migrationPercent(row) {
  const total = Number(row?.total_objects || 0)
  if (!total) return row?.status === 'completed' ? 100 : 0
  return Math.min(100, Math.round((Number(row.processed || 0) / total) * 100))
}

async function loadMigrations() {
  migrations.loading = true
  try {
    const data = await listStorageMigrations({ limit: 50 })
    migrations.items = Array.isArray(data?.items) ? data.items : []
  } catch (error) {
    migrations.items = []
  } finally {
    migrations.loading = false
  }
  ensureMigrationPolling()
}

function ensureMigrationPolling() {
  const active = migrations.items.some((item) => ['pending', 'running'].includes(item.status))
  if (active && !migrationTimer) {
    migrationTimer = setInterval(async () => {
      await loadMigrations()
    }, 3000)
  } else if (!active && migrationTimer) {
    clearInterval(migrationTimer)
    migrationTimer = null
  }
}

function openMigrationDialog() {
  Object.assign(migrationDialog, {
    visible: true,
    saving: false,
    name: '',
    sourceProviderId: '',
    targetProviderId: '',
    prefix: '',
    targetPrefix: '',
    overwrite: false,
    verify: true,
  })
  loadProviders()
}

async function saveMigration() {
  if (!migrationDialog.sourceProviderId || !migrationDialog.targetProviderId) {
    ElMessage.warning('请选择源 Provider 与目标 Provider')
    return
  }
  if (migrationDialog.sourceProviderId === migrationDialog.targetProviderId) {
    ElMessage.warning('源 Provider 与目标 Provider 不能相同')
    return
  }
  migrationDialog.saving = true
  try {
    await createStorageMigration({
      name: migrationDialog.name.trim() || undefined,
      source_provider_id: migrationDialog.sourceProviderId,
      target_provider_id: migrationDialog.targetProviderId,
      prefix: migrationDialog.prefix.trim() || undefined,
      target_prefix: migrationDialog.targetPrefix.trim() || undefined,
      overwrite: migrationDialog.overwrite,
      verify: migrationDialog.verify,
    })
    migrationDialog.visible = false
    ElMessage.success('迁移任务已创建')
    await loadMigrations()
  } catch (error) {
    // 错误提示由请求层统一处理
  } finally {
    migrationDialog.saving = false
  }
}

async function openMigrationDetail(row) {
  migrationDetail.item = { ...row }
  migrationDetail.visible = true
  try {
    migrationDetail.item = await getStorageMigration(row.id)
  } catch (error) {
    // 保留列表中的快照
  }
}

onMounted(async () => {
  if (canManage.value) await Promise.all([loadProviders(), loadUsages()])
  await loadStatus()
  await loadMigrations()
})

onBeforeUnmount(() => {
  if (migrationTimer) {
    clearInterval(migrationTimer)
    migrationTimer = null
  }
})
</script>

<style scoped>
.netops-storage-errors,
.netops-storage-browser {
  margin-top: 16px;
}

.netops-storage-key {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  word-break: break-all;
}

.audit-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 4px 0 12px;
}

.netops-storage-folders {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.netops-storage-folder {
  cursor: pointer;
}

.netops-storage-more {
  margin-top: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-form-hint {
  margin-left: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.netops-storage-content {
  max-height: 56vh;
  overflow: auto;
  margin: 0;
  padding: 12px 14px;
  background: var(--el-fill-color-lighter);
  border-radius: 8px;
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
}
</style>