<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><MagicStick /></el-icon></span>
          <h2>Prompt 中心</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ total }}</div>
        <div class="stat-label">Prompt 总数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ enabledCount }}</div>
        <div class="stat-label">已启用</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ sceneCount }}</div>
        <div class="stat-label">覆盖场景</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ versionSum }}</div>
        <div class="stat-label">版本累计</div>
      </div>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      每次保存都会追加一条版本记录；发布历史版本会以新版本号回滚内容，code 创建后不可修改。
    </div>

    <div class="netops-hint-strip" :class="{ 'netops-hint-strip--warning': !aiStatus.ai_enabled }">
      <span class="netops-hint-dot"></span>
      <span v-if="!aiStatus.loaded">正在读取 AI 开关状态…</span>
      <span v-else-if="aiStatus.ai_enabled">
        AI 已开启（外部模型：{{ aiStatus.external_enabled ? '允许' : '禁止' }}）。分析结果仅在手动触发时产生，全部请求会写入出向审计。
      </span>
      <span v-else>{{ aiStatus.message || 'AI 默认关闭：不会调用任何模型，Prompt 仅用于内容维护。' }}</span>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">Prompt 列表</span>
          <span class="toolbar-desc">按场景与关键词检索 AI 分析场景使用的系统提示词与用户模板。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" :loading="seeding" @click="handleSeed">
            <el-icon><Files /></el-icon>
            补齐内置
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openEditor()">
            <el-icon><Plus /></el-icon>
            新建 Prompt
          </el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input
            v-model="filters.keyword"
            clearable
            placeholder="搜索 code、名称或场景"
            style="width: 260px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-input
            v-model="filters.scene"
            clearable
            placeholder="场景（精确匹配）"
            style="width: 180px"
            @keyup.enter="reload"
            @clear="reload"
          />
          <el-select v-model="filters.enabled" clearable placeholder="启用状态" style="width: 130px" @change="reload">
            <el-option label="已启用" value="true" />
            <el-option label="已停用" value="false" />
          </el-select>
          <el-button @click="reload">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading" :data="rows" row-key="id" stripe @row-click="openDetail">
        <el-table-column label="Code / 名称" min-width="240">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.code }}</span>
              <span class="netops-device-sub">{{ row.name }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="scene" label="场景" width="180">
          <template #default="{ row }">{{ row.scene || '-' }}</template>
        </el-table-column>
        <el-table-column label="厂商 / 平台" width="170">
          <template #default="{ row }">{{ [row.vendor, row.platform].filter(Boolean).join(' / ') || 'all' }}</template>
        </el-table-column>
        <el-table-column label="温度 / Tokens" width="150">
          <template #default="{ row }">{{ row.temperature }} / {{ row.max_tokens }}</template>
        </el-table-column>
        <el-table-column label="版本" width="80">
          <template #default="{ row }">v{{ row.version }}</template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="row.enabled ? 'success' : 'info'">{{ row.enabled ? '已启用' : '已停用' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="更新时间" width="170">
          <template #default="{ row }">{{ formatTime(row.updated_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">详情</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openEditor(row)">编辑</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openCopy(row)">复制</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无 Prompt，可点击「补齐内置」初始化" :image-size="80" />
        </template>
      </el-table>

      <div class="workbench-pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @size-change="reload"
          @current-change="load"
        />
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">AI 分析 / 用量 / 审计</span>
          <span class="toolbar-desc">四类分析仅在 AI 开启且手动触发时运行；用量按天与场景聚合，审计读取出向决策与 AI 变更事件。</span>
        </div>
        <div class="workbench-card-actions">
          <el-select v-model="analysisKind" style="width: 140px">
            <el-option v-for="item in analysisKinds" :key="item.value" :label="item.label" :value="item.value" />
          </el-select>
          <el-button :disabled="!aiStatus.ai_enabled" :loading="analyzing" @click="runAnalysis">运行分析</el-button>
          <el-button :loading="usageLoading" @click="loadUsage">
            <el-icon><RefreshRight /></el-icon>
            刷新用量
          </el-button>
        </div>
      </div>

      <el-tabs v-model="aiTab" @tab-change="onAiTabChange">
        <el-tab-pane label="分析" name="analysis">
          <el-alert
            v-if="!aiStatus.ai_enabled"
            class="ai-disabled-alert"
            type="warning"
            :closable="false"
            show-icon
            :title="aiStatus.message || 'AI 默认关闭：不会调用任何模型。'"
          />
          <el-form label-width="110px" label-position="right">
            <template v-if="analysisKind === 'command'">
              <el-form-item label="命令" required>
                <el-input v-model="analysisForm.command" placeholder="如 show ip route" />
              </el-form-item>
              <el-form-item label="命令输出" required>
                <el-input v-model="analysisForm.output" type="textarea" :rows="6" placeholder="粘贴原始 CLI 输出" />
              </el-form-item>
            </template>
            <template v-else-if="analysisKind === 'config'">
              <el-form-item label="配置文本" required>
                <el-input v-model="analysisForm.config_text" type="textarea" :rows="8" placeholder="粘贴设备配置" />
              </el-form-item>
            </template>
            <template v-else-if="analysisKind === 'diff'">
              <el-form-item label="Diff 文本" required>
                <el-input v-model="analysisForm.diff_text" type="textarea" :rows="8" placeholder="粘贴配置 Diff" />
              </el-form-item>
            </template>
            <template v-else>
              <el-form-item label="告警标题" required>
                <el-input v-model="analysisForm.alarm_title" />
              </el-form-item>
              <el-form-item label="级别" required>
                <el-input v-model="analysisForm.severity" placeholder="如 major" style="width: 180px" />
              </el-form-item>
              <el-form-item label="原始内容">
                <el-input v-model="analysisForm.raw_content" type="textarea" :rows="4" />
              </el-form-item>
              <el-form-item label="上下文 JSON">
                <el-input v-model="analysisForm.context_data" type="textarea" :rows="4" placeholder="{}" />
              </el-form-item>
            </template>
            <el-form-item label="设备 ID">
              <el-input v-model="analysisForm.device_id" placeholder="可选" style="width: 240px" />
            </el-form-item>
          </el-form>
          <div v-if="analysisResult" class="ai-result">
            <div class="ai-result-head">
              <span class="prompt-block-title">分析结果</span>
              <el-tag size="small" effect="plain">{{ analysisResult.request_id || '-' }}</el-tag>
            </div>
            <pre class="prompt-pre">{{ analysisResultText }}</pre>
          </div>
        </el-tab-pane>

        <el-tab-pane label="用量" name="usage">
          <div class="ai-usage-toolbar">
            <el-select v-model="usageDays" style="width: 130px" @change="loadUsage">
              <el-option label="最近 7 天" :value="7" />
              <el-option label="最近 30 天" :value="30" />
              <el-option label="最近 90 天" :value="90" />
            </el-select>
            <span class="toolbar-desc">请求 {{ usage.totals.requests }} · 输入 {{ usage.totals.input_tokens }} · 输出 {{ usage.totals.output_tokens }} · 估算成本 {{ usage.totals.estimated_cost }}</span>
          </div>
          <el-table v-loading="usageLoading" :data="usage.by_date" size="small" stripe empty-text="暂无用量记录">
            <el-table-column prop="date" label="日期" width="130" />
            <el-table-column prop="requests" label="请求" width="90" />
            <el-table-column prop="input_tokens" label="输入 Tokens" width="130" />
            <el-table-column prop="output_tokens" label="输出 Tokens" width="130" />
            <el-table-column prop="estimated_cost" label="估算成本" width="120" />
            <el-table-column prop="success_count" label="成功" width="90" />
            <el-table-column prop="error_count" label="失败" width="90" />
          </el-table>
          <div class="ai-scene-list">
            <div v-for="item in usage.by_scene" :key="item.scene" class="ai-scene-item">
              <span class="ai-scene-name">{{ item.scene || '未分类' }}</span>
              <span class="ai-scene-meta">{{ item.requests }} 次 · {{ item.input_tokens + item.output_tokens }} Tokens · 成本 {{ item.estimated_cost }}</span>
            </div>
            <el-empty v-if="!usage.by_scene.length" description="暂无场景用量" :image-size="70" />
          </div>
        </el-tab-pane>

        <el-tab-pane label="审计" name="audit">
          <div class="ai-usage-toolbar">
            <el-select v-model="auditFilters.source" style="width: 150px" @change="reloadAiAudit">
              <el-option label="出向决策" value="outbound" />
              <el-option label="AI 变更事件" value="events" />
            </el-select>
            <el-input v-model="auditFilters.scene" clearable placeholder="场景" style="width: 150px" @keyup.enter="reloadAiAudit" />
            <el-input v-model="auditFilters.status" clearable placeholder="状态" style="width: 130px" @keyup.enter="reloadAiAudit" />
            <el-button :loading="aiAuditLoading" @click="reloadAiAudit">查询</el-button>
          </div>
          <el-table v-loading="aiAuditLoading" :data="aiAudit.items" size="small" stripe empty-text="暂无审计记录">
            <template v-if="auditFilters.source === 'outbound'">
              <el-table-column prop="request_id" label="请求" min-width="170" show-overflow-tooltip />
              <el-table-column prop="scene" label="场景" width="120" />
              <el-table-column prop="decision" label="决策" width="100" />
              <el-table-column prop="status" label="状态" width="100" />
              <el-table-column prop="model_code" label="模型" width="150" show-overflow-tooltip />
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
            </template>
            <template v-else>
              <el-table-column prop="event_type" label="事件" min-width="190" show-overflow-tooltip />
              <el-table-column prop="target_type" label="对象" width="130" />
              <el-table-column prop="actor_username" label="操作人" width="110" />
              <el-table-column prop="status" label="状态" width="100" />
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
            </template>
          </el-table>
          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="aiAudit.page"
              v-model:page-size="aiAudit.page_size"
              :total="aiAudit.total"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @size-change="reloadAiAudit"
              @current-change="loadAiAudit"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog
      v-model="editorVisible"
      :title="editorMode === 'create' ? '新建 Prompt' : `编辑 ${editorForm.code}`"
      width="760px"
      destroy-on-close
    >
      <el-form label-width="120px" label-position="right">
        <el-form-item label="Code" required>
          <el-input v-model="editorForm.code" :disabled="editorMode === 'edit'" placeholder="大写字母开头，仅含大写字母、数字与下划线" />
        </el-form-item>
        <el-form-item label="名称" required>
          <el-input v-model="editorForm.name" maxlength="128" show-word-limit />
        </el-form-item>
        <el-form-item label="场景" required>
          <el-input v-model="editorForm.scene" placeholder="如 command_explain、alarm_analysis" />
        </el-form-item>
        <el-form-item label="厂商 / 平台">
          <div class="prompt-inline-fields">
            <el-input v-model="editorForm.vendor" placeholder="all" />
            <el-input v-model="editorForm.platform" placeholder="all" />
          </div>
        </el-form-item>
        <el-form-item label="系统提示词" required>
          <el-input v-model="editorForm.system_prompt" type="textarea" :rows="5" />
        </el-form-item>
        <el-form-item label="用户模板" required>
          <el-input v-model="editorForm.user_prompt_template" type="textarea" :rows="6" />
        </el-form-item>
        <el-form-item label="输出 Schema">
          <el-input v-model="editorForm.output_schema" type="textarea" :rows="3" placeholder="{}" />
        </el-form-item>
        <el-form-item label="温度 / Tokens">
          <div class="prompt-inline-fields">
            <el-input-number v-model="editorForm.temperature" :min="0" :max="2" :step="0.1" :precision="1" />
            <el-input-number v-model="editorForm.max_tokens" :min="64" :max="32768" :step="256" />
          </div>
        </el-form-item>
        <el-form-item label="启用">
          <el-switch v-model="editorForm.enabled" />
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="editorForm.change_reason" maxlength="500" show-word-limit placeholder="可选，写入版本记录" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveEditor">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="copyVisible" title="复制 Prompt" width="560px" destroy-on-close>
      <el-form label-width="100px" label-position="right">
        <el-form-item label="源 Prompt">
          <span class="toolbar-desc">{{ copySource.code }} · v{{ copySource.version }} · {{ copySource.name }}</span>
        </el-form-item>
        <el-form-item label="新 Code" required>
          <el-input v-model="copyForm.code" placeholder="大写字母开头，仅含大写字母、数字与下划线" />
        </el-form-item>
        <el-form-item label="新名称">
          <el-input v-model="copyForm.name" maxlength="128" show-word-limit :placeholder="`${copySource.name || 'Prompt'} (Copy)`" />
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="copyForm.change_reason" maxlength="500" show-word-limit placeholder="可选，写入新 Prompt 的 v1 版本记录" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="copyVisible = false">取消</el-button>
        <el-button type="primary" :loading="copying" @click="submitCopy">复制</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="compareVisible" title="版本对比" width="860px" destroy-on-close>
      <div v-if="compareResult" class="version-compare">
        <div class="version-compare-head">
          <el-tag effect="plain">v{{ compareResult.left.version }}</el-tag>
          <span class="version-compare-arrow">→</span>
          <el-tag effect="plain" type="success">v{{ compareResult.right.version }}</el-tag>
          <span class="toolbar-desc">
            变更字段：{{ compareResult.changed_fields.length ? compareResult.changed_fields.map(fieldLabel).join('、') : '无差异' }}
          </span>
        </div>
        <div v-for="(lines, field) in compareResult.diff" :key="field" class="prompt-block">
          <div class="prompt-block-title">{{ fieldLabel(field) }}</div>
          <pre class="prompt-pre">{{ lines.join('\n') }}</pre>
        </div>
        <div v-if="parameterDiff" class="prompt-block">
          <div class="prompt-block-title">采样参数</div>
          <pre class="prompt-pre">{{ parameterDiff }}</pre>
        </div>
        <el-empty
          v-if="!Object.keys(compareResult.diff).length && !parameterDiff"
          description="两个版本内容一致"
          :image-size="70"
        />
      </div>
    </el-dialog>

    <el-drawer v-model="detailVisible" title="Prompt 详情" size="680px">
      <div v-if="detail" class="prompt-detail">
        <div class="prompt-detail-head">
          <div>
            <div class="prompt-detail-title">{{ detail.code }}</div>
            <div class="prompt-detail-sub">{{ detail.name }} · {{ detail.scene }}</div>
          </div>
          <el-tag :type="detail.enabled ? 'success' : 'info'">{{ detail.enabled ? '已启用' : '已停用' }}</el-tag>
        </div>

        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="当前版本">v{{ detail.version }}</el-descriptions-item>
          <el-descriptions-item label="厂商 / 平台">{{ [detail.vendor, detail.platform].filter(Boolean).join(' / ') || 'all' }}</el-descriptions-item>
          <el-descriptions-item label="温度">{{ detail.temperature }}</el-descriptions-item>
          <el-descriptions-item label="Max Tokens">{{ detail.max_tokens }}</el-descriptions-item>
          <el-descriptions-item label="创建人">{{ detail.created_by || '-' }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatTime(detail.updated_at) }}</el-descriptions-item>
        </el-descriptions>

        <el-tabs v-model="detailTab">
          <el-tab-pane label="当前内容" name="content">
            <div class="prompt-block">
              <div class="prompt-block-title">系统提示词</div>
              <pre class="prompt-pre">{{ detail.system_prompt || '-' }}</pre>
            </div>
            <div class="prompt-block">
              <div class="prompt-block-title">用户模板</div>
              <pre class="prompt-pre">{{ detail.user_prompt_template || '-' }}</pre>
            </div>
            <div class="prompt-block">
              <div class="prompt-block-title">输出 Schema</div>
              <pre class="prompt-pre">{{ detail.output_schema || '{}' }}</pre>
            </div>
          </el-tab-pane>

          <el-tab-pane label="版本历史" name="versions">
            <div class="version-compare-toolbar">
              <span class="toolbar-desc">勾选两个版本后对比系统提示词、用户模板、输出 Schema 与采样参数的差异。</span>
              <el-button
                size="small"
                :disabled="versionSelection.length !== 2"
                :loading="comparing"
                @click="handleCompare"
              >对比所选版本</el-button>
            </div>
            <el-table
              v-loading="versionsLoading"
              :data="versions"
              size="small"
              stripe
              row-key="version"
              @selection-change="versionSelection = $event"
            >
              <el-table-column type="selection" width="44" />
              <el-table-column label="版本" width="80">
                <template #default="{ row }">v{{ row.version }}</template>
              </el-table-column>
              <el-table-column prop="change_type" label="类型" width="90" />
              <el-table-column prop="change_reason" label="说明" min-width="180">
                <template #default="{ row }">{{ row.change_reason || '-' }}</template>
              </el-table-column>
              <el-table-column label="来源版本" width="90">
                <template #default="{ row }">{{ row.restored_from_version ? `v${row.restored_from_version}` : '-' }}</template>
              </el-table-column>
              <el-table-column label="创建人" width="100">
                <template #default="{ row }">{{ row.created_by || '-' }}</template>
              </el-table-column>
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <el-table-column label="操作" width="90" fixed="right">
                <template #default="{ row }">
                  <el-button
                    v-if="canManage"
                    link
                    type="primary"
                    size="small"
                    :disabled="row.version === detail.version"
                    @click="handlePublish(row)"
                  >发布</el-button>
                </template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无版本记录" :image-size="70" />
              </template>
            </el-table>
          </el-tab-pane>

          <el-tab-pane label="变更审计" name="audit">
            <el-table v-loading="auditLoading" :data="auditRows" size="small" stripe>
              <el-table-column prop="event_type" label="事件" min-width="170" />
              <el-table-column prop="actor_username" label="操作人" width="110" />
              <el-table-column prop="summary" label="摘要" min-width="200">
                <template #default="{ row }">{{ row.summary || '-' }}</template>
              </el-table-column>
              <el-table-column label="时间" width="170">
                <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
              </el-table-column>
              <template #empty>
                <el-empty description="暂无审计记录" :image-size="70" />
              </template>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Files, MagicStick, Plus, RefreshRight } from '@element-plus/icons-vue'
import {
  analyzeAlarm,
  analyzeCommand,
  analyzeConfig,
  analyzeDiff,
  comparePromptVersions,
  copyPrompt,
  createPrompt,
  getAIAudit,
  getAIStatus,
  getAIUsage,
  getPrompt,
  getPromptAudit,
  listPromptVersions,
  listPrompts,
  publishPrompt,
  seedPrompts,
  updatePrompt,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.knowledge.manage'))

const loading = ref(false)
const seeding = ref(false)
const saving = ref(false)
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const filters = ref({ keyword: '', scene: '', enabled: '' })

const editorVisible = ref(false)
const editorMode = ref('create')
const editorForm = ref(emptyForm())

const detailVisible = ref(false)
const detail = ref(null)
const detailTab = ref('content')
const versions = ref([])
const versionsLoading = ref(false)
const versionSelection = ref([])
const auditRows = ref([])
const auditLoading = ref(false)

const copyVisible = ref(false)
const copying = ref(false)
const copySource = ref({})
const copyForm = reactive({ code: '', name: '', change_reason: '' })
const compareVisible = ref(false)
const comparing = ref(false)
const compareResult = ref(null)

const COMPARE_FIELD_LABELS = {
  system_prompt: '系统提示词',
  user_prompt_template: '用户模板',
  output_schema: '输出 Schema',
  temperature: '温度',
  max_tokens: 'Max Tokens',
}

function fieldLabel(field) {
  return COMPARE_FIELD_LABELS[field] || field
}

const parameterDiff = computed(() => {
  const result = compareResult.value
  if (!result?.left || !result?.right) return ''
  const lines = []
  if (Number(result.left.temperature) !== Number(result.right.temperature)) {
    lines.push(`温度：${result.left.temperature} → ${result.right.temperature}`)
  }
  if (Number(result.left.max_tokens) !== Number(result.right.max_tokens)) {
    lines.push(`Max Tokens：${result.left.max_tokens} → ${result.right.max_tokens}`)
  }
  return lines.join('\n')
})

const analysisKinds = [
  { value: 'command', label: '命令解释' },
  { value: 'config', label: '配置解析' },
  { value: 'diff', label: '配置 Diff' },
  { value: 'alarm', label: '告警分析' },
]
const aiTab = ref('analysis')
const aiStatus = reactive({
  loaded: false,
  ai_enabled: false,
  external_enabled: false,
  message: '',
})
const analysisKind = ref('command')
const analysisForm = reactive(emptyAnalysisForm())
const analysisResult = ref(null)
const analyzing = ref(false)
const usageDays = ref(7)
const usageLoading = ref(false)
const usage = reactive({
  totals: { requests: 0, input_tokens: 0, output_tokens: 0, estimated_cost: 0 },
  by_date: [],
  by_scene: [],
})
const auditFilters = reactive({ source: 'outbound', scene: '', status: '' })
const aiAudit = reactive({ items: [], total: 0, page: 1, page_size: 20 })
const aiAuditLoading = ref(false)

const analysisResultText = computed(() =>
  analysisResult.value ? JSON.stringify(analysisResult.value, null, 2) : ''
)

function emptyAnalysisForm() {
  return {
    command: '',
    output: '',
    config_text: '',
    diff_text: '',
    alarm_title: '',
    severity: '',
    raw_content: '',
    context_data: '{}',
    device_id: '',
  }
}

const enabledCount = computed(() => rows.value.filter((row) => row.enabled).length)
const sceneCount = computed(() => new Set(rows.value.map((row) => row.scene).filter(Boolean)).size)
const versionSum = computed(() => rows.value.reduce((sum, row) => sum + (Number(row.version) || 0), 0))

function emptyForm() {
  return {
    code: '',
    name: '',
    scene: '',
    vendor: 'all',
    platform: 'all',
    system_prompt: '',
    user_prompt_template: '',
    output_schema: '{}',
    temperature: 0.2,
    max_tokens: 2048,
    enabled: true,
    change_reason: '',
  }
}

function errorText(error, fallback) {
  const detailText = error?.response?.data?.detail
  if (typeof detailText === 'string') return detailText
  if (Array.isArray(detailText)) return detailText.join('；')
  return error?.message || fallback
}

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function load() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
      keyword: filters.value.keyword || '',
      scene: filters.value.scene || '',
      enabled: filters.value.enabled === '' ? '' : filters.value.enabled,
    }
    const data = await listPrompts(params)
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    rows.value = []
    total.value = 0
    ElMessage.error(errorText(error, '加载 Prompt 列表失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function openEditor(row) {
  if (row) {
    editorMode.value = 'edit'
    editorForm.value = {
      ...emptyForm(),
      ...row,
      output_schema: row.output_schema || '{}',
      change_reason: '',
    }
  } else {
    editorMode.value = 'create'
    editorForm.value = emptyForm()
  }
  editorVisible.value = true
}

async function saveEditor() {
  const form = editorForm.value
  if (!form.code || !form.name || !form.scene || !form.system_prompt || !form.user_prompt_template) {
    ElMessage.warning('请填写 Code、名称、场景、系统提示词与用户模板')
    return
  }
  saving.value = true
  try {
    if (editorMode.value === 'create') {
      await createPrompt(form)
      ElMessage.success('Prompt 已创建')
    } else {
      await updatePrompt(form.id, form)
      ElMessage.success('Prompt 已更新')
    }
    editorVisible.value = false
    await load()
    if (detailVisible.value && form.id) await openDetail({ id: form.id })
  } catch (error) {
    ElMessage.error(errorText(error, '保存 Prompt 失败'))
  } finally {
    saving.value = false
  }
}

function openCopy(row) {
  if (!row?.id) return
  copySource.value = row
  copyForm.code = row.code ? `${row.code}_COPY` : ''
  copyForm.name = `${row.name || row.code || 'Prompt'} (Copy)`
  copyForm.change_reason = ''
  copyVisible.value = true
}

async function submitCopy() {
  if (!copySource.value?.id) return
  if (!copyForm.code.trim()) {
    ElMessage.warning('新 Code 不能为空')
    return
  }
  copying.value = true
  try {
    const data = await copyPrompt(copySource.value.id, {
      code: copyForm.code.trim(),
      name: copyForm.name.trim(),
      change_reason: copyForm.change_reason.trim(),
    })
    ElMessage.success(`已复制为 ${data?.code || copyForm.code}`)
    copyVisible.value = false
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '复制 Prompt 失败'))
  } finally {
    copying.value = false
  }
}

async function handleCompare() {
  if (!detail.value?.id || versionSelection.value.length !== 2) return
  const versionsToCompare = versionSelection.value.map((item) => Number(item.version)).sort((a, b) => a - b)
  comparing.value = true
  try {
    compareResult.value = await comparePromptVersions(detail.value.id, {
      left_version: versionsToCompare[0],
      right_version: versionsToCompare[1],
    })
    compareVisible.value = true
  } catch (error) {
    compareResult.value = null
    ElMessage.error(errorText(error, '对比版本失败'))
  } finally {
    comparing.value = false
  }
}

async function handleSeed() {
  seeding.value = true
  try {
    const data = await seedPrompts()
    ElMessage.success(`已补齐 ${data?.inserted || 0} 条内置 Prompt`)
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '补齐内置 Prompt 失败'))
  } finally {
    seeding.value = false
  }
}

async function openDetail(row) {
  if (!row?.id) return
  detail.value = row
  detailVisible.value = true
  detailTab.value = 'content'
  versionSelection.value = []
  compareResult.value = null
  try {
    const data = await getPrompt(row.id)
    if (data) {
      detail.value = data
      versions.value = data.versions || []
    }
  } catch (error) {
    ElMessage.error(errorText(error, '加载 Prompt 详情失败'))
  }
  loadVersions(row.id)
  loadAudit(row.id)
}

async function loadVersions(id) {
  versionsLoading.value = true
  try {
    const data = await listPromptVersions(id)
    versions.value = data?.items || []
    versionSelection.value = []
  } catch (error) {
    versions.value = []
    ElMessage.error(errorText(error, '加载版本历史失败'))
  } finally {
    versionsLoading.value = false
  }
}

async function loadAudit(id) {
  auditLoading.value = true
  try {
    const data = await getPromptAudit(id, { limit: 50 })
    auditRows.value = data?.items || []
  } catch (error) {
    auditRows.value = []
    ElMessage.error(errorText(error, '加载变更审计失败'))
  } finally {
    auditLoading.value = false
  }
}

async function handlePublish(version) {
  if (!detail.value?.id) return
  try {
    await ElMessageBox.confirm(
      `发布后会把 v${version.version} 的内容复制为新的当前版本，是否继续？`,
      '发布历史版本',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    const data = await publishPrompt(detail.value.id, { version: version.version })
    ElMessage.success(`已发布，当前版本 v${data?.version ?? '-'}`)
    detail.value = data
    await loadVersions(detail.value.id)
    await loadAudit(detail.value.id)
    await load()
  } catch (error) {
    ElMessage.error(errorText(error, '发布版本失败'))
  }
}

async function loadAIStatus() {
  try {
    const data = await getAIStatus()
    aiStatus.ai_enabled = Boolean(data?.ai_enabled)
    aiStatus.external_enabled = Boolean(data?.external_enabled)
    aiStatus.message = data?.status?.message || ''
  } catch (error) {
    aiStatus.message = errorText(error, '读取 AI 开关状态失败')
  } finally {
    aiStatus.loaded = true
  }
}

async function runAnalysis() {
  if (!aiStatus.ai_enabled) {
    ElMessage.warning(aiStatus.message || 'AI 默认关闭，暂不可运行分析')
    return
  }
  const form = analysisForm
  const senders = { command: analyzeCommand, config: analyzeConfig, diff: analyzeDiff, alarm: analyzeAlarm }
  const payload = { device_id: form.device_id || '' }
  if (analysisKind.value === 'command') {
    payload.command = form.command
    payload.output = form.output
  } else if (analysisKind.value === 'config') {
    payload.config_text = form.config_text
  } else if (analysisKind.value === 'diff') {
    payload.diff_text = form.diff_text
  } else {
    payload.alarm_title = form.alarm_title
    payload.severity = form.severity
    payload.raw_content = form.raw_content
    payload.context_data = form.context_data
  }
  analyzing.value = true
  try {
    const data = await senders[analysisKind.value](payload)
    analysisResult.value = data?.result || null
    ElMessage.success('分析完成')
  } catch (error) {
    analysisResult.value = null
    ElMessage.error(errorText(error, '分析失败'))
  } finally {
    analyzing.value = false
  }
}

async function loadUsage() {
  usageLoading.value = true
  try {
    const data = await getAIUsage({ days: usageDays.value })
    usage.totals = data?.totals || usage.totals
    usage.by_date = Array.isArray(data?.by_date) ? data.by_date : []
    usage.by_scene = Array.isArray(data?.by_scene) ? data.by_scene : []
  } catch (error) {
    usage.by_date = []
    usage.by_scene = []
    ElMessage.error(errorText(error, '加载用量失败'))
  } finally {
    usageLoading.value = false
  }
}

async function loadAiAudit() {
  aiAuditLoading.value = true
  try {
    const data = await getAIAudit({
      source: auditFilters.source,
      scene: auditFilters.scene || '',
      status: auditFilters.status || '',
      page: aiAudit.page,
      page_size: aiAudit.page_size,
    })
    aiAudit.items = Array.isArray(data?.items) ? data.items : []
    aiAudit.total = data?.total || 0
  } catch (error) {
    aiAudit.items = []
    aiAudit.total = 0
    ElMessage.error(errorText(error, '加载 AI 审计失败'))
  } finally {
    aiAuditLoading.value = false
  }
}

function reloadAiAudit() {
  aiAudit.page = 1
  loadAiAudit()
}

function onAiTabChange(name) {
  if (name === 'usage') loadUsage()
  if (name === 'audit') loadAiAudit()
}

onMounted(() => {
  load()
  loadAIStatus()
})
</script>

<style scoped>
.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  line-height: 1.6;
}

.netops-hint-dot {
  flex: 0 0 auto;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
}

.netops-hint-strip--warning {
  background: var(--el-color-warning-light-9);
  color: var(--el-color-warning-dark-2);
}

.netops-hint-strip--warning .netops-hint-dot {
  background: var(--el-color-warning);
}

.ai-disabled-alert {
  margin-bottom: 12px;
}

.ai-result {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.ai-result-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ai-usage-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.ai-scene-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 12px;
}

.ai-scene-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
}

.ai-scene-name {
  font-weight: 600;
}

.ai-scene-meta {
  color: var(--el-text-color-secondary);
}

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

.prompt-inline-fields {
  display: flex;
  gap: 12px;
  width: 100%;
}

.version-compare-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.version-compare {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.version-compare-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.version-compare-arrow {
  color: var(--el-text-color-secondary);
}

.prompt-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.prompt-detail-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.prompt-detail-title {
  font-size: 16px;
  font-weight: 600;
}

.prompt-detail-sub {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.prompt-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
}

.prompt-block-title {
  font-weight: 600;
  font-size: 13px;
}

.prompt-pre {
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 260px;
  overflow: auto;
}
</style>
