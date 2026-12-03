<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><DocumentCopy /></el-icon></span>
          <h2>配置备份</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action" @click="switchTab('overview')">
        <div class="stat-value">{{ stats.total_snapshots || 0 }}</div>
        <div class="stat-label">配置快照</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="todayCardClass" @click="switchTab('overview')">
        <div class="stat-value">{{ stats.today?.total || 0 }}</div>
        <div class="stat-label">今日备份</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" @click="switchTab('coverage')">
        <div class="stat-value">{{ stats.total_devices_backed || 0 }}</div>
        <div class="stat-label">已备份设备</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ policyTotal }}</div>
        <div class="stat-label">备份策略</div>
      </button>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">备份概览、配置快照与备份记录</span>
          <span class="toolbar-desc">快照内容从对象存储读取，备份按策略由 worker 定时执行。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="reloadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canBackup" type="primary" :loading="running" @click="runNow">
            <el-icon><VideoPlay /></el-icon>
            立即备份
          </el-button>
          <el-button v-if="canManage" @click="openRetention">保留策略</el-button>
          <el-button v-if="canManage" @click="openSchedule">备份调度</el-button>
        </div>
      </div>

      <el-tabs v-model="activeTab">
        <el-tab-pane label="备份概览" name="overview">
          <div class="workbench-inline-tip">
            今日口径{{ stats.today_source === 'ledger' ? '取自执行台账，可区分成功、失败与跳过' : '取自快照记录（当日暂无执行台账），未观测设备为在线但今日尚未产生快照' }}；
            服务器资产不在配置备份范围内，已从统计中排除。
          </div>

          <div class="netops-stats-row">
            <div class="netops-stat">
              <div class="netops-stat-label">今日成功</div>
              <div class="netops-stat-value">{{ stats.today?.success || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">今日失败</div>
              <div class="netops-stat-value netops-stat-value--danger">{{ stats.today?.failed || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">今日跳过</div>
              <div class="netops-stat-value">{{ stats.today?.skipped || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">今日未观测</div>
              <div class="netops-stat-value">{{ stats.today?.unobserved || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">存储占用</div>
              <div class="netops-stat-value">{{ formatSize(stats.storage_bytes) }}</div>
            </div>
          </div>

          <div class="netops-overview-grid">
            <div class="netops-overview-panel">
              <div class="netops-overview-title">近 {{ stats.history_days || 7 }} 日备份趋势</div>
              <el-table :data="stats.daily_history || []" size="small" empty-text="近 7 日暂无备份">
                <el-table-column prop="date" label="日期" min-width="110" />
                <el-table-column prop="scheduled" label="定时" width="80" />
                <el-table-column prop="manual" label="手动" width="80" />
                <el-table-column prop="other" label="其他" width="80" />
                <el-table-column prop="total" label="合计" width="80" />
              </el-table>
            </div>

            <div class="netops-overview-panel">
              <div class="netops-overview-title">最近备份</div>
              <el-table :data="stats.recent_backups || []" size="small" empty-text="暂无快照">
                <el-table-column prop="hostname" label="设备" min-width="130" show-overflow-tooltip />
                <el-table-column prop="trigger" label="触发" width="90" />
                <el-table-column prop="timestamp" label="采集时间" width="180" show-overflow-tooltip />
                <el-table-column label="大小" width="90">
                  <template #default="{ row }">{{ formatSize(row.size) }}</template>
                </el-table-column>
              </el-table>
            </div>
          </div>

          <div class="netops-overview-title netops-overview-title--section">
            设备备份覆盖（共 {{ stats.device_stats_total || 0 }} 台）
          </div>
          <el-table v-loading="statsLoading" :data="stats.device_stats || []" size="small" stripe empty-text="暂无设备">
            <el-table-column prop="hostname" label="设备" min-width="150" />
            <el-table-column prop="ip_address" label="管理 IP" width="140" />
            <el-table-column prop="platform" label="平台" width="130" />
            <el-table-column prop="status" label="状态" width="90" />
            <el-table-column prop="backup_count" label="备份次数" width="100" />
            <el-table-column prop="last_trigger" label="最近触发" width="100" />
            <el-table-column prop="latest_backup" label="最近备份时间" width="190" show-overflow-tooltip />
          </el-table>

          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="devicePage"
              v-model:page-size="devicePageSize"
              :total="stats.device_stats_total || 0"
              :page-sizes="[20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadStats"
              @size-change="reloadStats"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="备份覆盖" name="coverage">
          <div class="workbench-inline-tip">
            只列出具备厂商默认备份命令或已发布平台备份动作的网络设备；服务器资产不在范围内。未备份设备同样列出，可直接发起首次备份。
          </div>

          <div class="netops-stats-row netops-stats-row--coverage">
            <div class="netops-stat">
              <div class="netops-stat-label">可备份设备</div>
              <div class="netops-stat-value">{{ coverage.summary?.total || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">已备份</div>
              <div class="netops-stat-value">{{ coverage.summary?.backed || 0 }}</div>
            </div>
            <div class="netops-stat">
              <div class="netops-stat-label">未备份</div>
              <div class="netops-stat-value netops-stat-value--danger">{{ coverage.summary?.unbacked || 0 }}</div>
            </div>
          </div>

          <div class="netops-coverage-grid">
            <div class="netops-coverage-tree">
              <div class="netops-overview-title">站点范围</div>
              <el-tree
                :data="coverage.tree || []"
                node-key="id"
                :props="{ label: 'label', children: 'children' }"
                default-expand-all
                :expand-on-click-node="false"
                @node-click="applyTreeBranch"
              >
                <template #default="{ data }">
                  <span class="netops-tree-node">
                    <span class="netops-tree-label">{{ data.label }}</span>
                    <span class="netops-tree-count">{{ data.count }}</span>
                  </span>
                </template>
              </el-tree>
            </div>

            <div class="netops-coverage-main">
              <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
                <div class="workbench-toolbar-left">
                  <el-input v-model="coverageFilters.search" clearable placeholder="搜索主机名、IP 或站点" style="width: 220px" @keyup.enter="reloadCoverage" @clear="reloadCoverage" />
                  <el-select v-model="coverageFilters.site_id" clearable placeholder="站点" style="width: 150px" @change="reloadCoverage">
                    <el-option label="未分配站点" value="unassigned" />
                    <el-option
                      v-for="item in coverage.options?.sites?.items || []"
                      :key="item.value"
                      :label="`${item.label}（${item.count}）`"
                      :value="item.value"
                    />
                  </el-select>
                  <el-select v-model="coverageFilters.asset_type" clearable placeholder="资产类型" style="width: 130px" @change="reloadCoverage">
                    <el-option
                      v-for="item in coverage.options?.asset_types?.items || []"
                      :key="item.value"
                      :label="`${item.label}（${item.count}）`"
                      :value="item.value"
                    />
                  </el-select>
                  <el-select v-model="coverageFilters.device_category" clearable placeholder="设备类别" style="width: 130px" @change="reloadCoverage">
                    <el-option
                      v-for="item in coverage.options?.device_categories?.items || []"
                      :key="item.value"
                      :label="`${item.label}（${item.count}）`"
                      :value="item.value"
                    />
                  </el-select>
                  <el-select v-model="coverageFilters.device_role" clearable placeholder="角色" style="width: 130px" @change="reloadCoverage">
                    <el-option
                      v-for="item in coverage.options?.device_roles?.items || []"
                      :key="item.value"
                      :label="`${item.label}（${item.count}）`"
                      :value="item.value"
                    />
                  </el-select>
                  <el-button @click="reloadCoverage">查询</el-button>
                  <el-button v-if="hasCoverageFilters" link @click="resetCoverageFilters">重置</el-button>
                </div>
              </div>

              <el-table v-loading="coverageLoading" :data="coverage.items || []" size="small" stripe empty-text="暂无可备份设备">
                <el-table-column prop="hostname" label="设备" min-width="150" show-overflow-tooltip />
                <el-table-column prop="ip_address" label="管理 IP" width="140" />
                <el-table-column prop="platform" label="平台" width="130" />
                <el-table-column prop="site_name" label="站点" min-width="120" show-overflow-tooltip />
                <el-table-column prop="asset_type" label="资产类型" width="110" />
                <el-table-column prop="device_category" label="类别" width="100" />
                <el-table-column prop="device_role" label="角色" width="100" />
                <el-table-column label="备份状态" width="110">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.backup_count > 0 ? 'success' : 'warning'">
                      {{ row.backup_count > 0 ? `已备份 ${row.backup_count}` : '未备份' }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="latest_backup" label="最近备份时间" width="190" show-overflow-tooltip />
              </el-table>

              <div class="workbench-pagination">
                <el-pagination
                  v-model:current-page="coveragePage"
                  v-model:page-size="coveragePageSize"
                  :total="coverage.total || 0"
                  :page-sizes="[20, 50, 100]"
                  layout="total, sizes, prev, pager, next"
                  @current-change="loadCoverage"
                  @size-change="reloadCoverage"
                />
              </div>
            </div>
          </div>
        </el-tab-pane>

        <el-tab-pane label="配置快照" name="snapshots">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-input v-model="snapshotFilters.search" clearable placeholder="搜索主机名或管理 IP" style="width: 240px" @keyup.enter="loadSnapshots" @clear="reloadSnapshots" />
              <el-select v-model="snapshotFilters.config_type" clearable placeholder="配置类型" style="width: 130px" @change="reloadSnapshots">
                <el-option label="运行配置" value="running" />
                <el-option label="启动配置" value="startup" />
              </el-select>
              <el-button @click="reloadSnapshots">查询</el-button>
            </div>
          </div>

          <el-table v-loading="snapshotLoading" :data="snapshots" stripe>
            <el-table-column prop="hostname" label="设备" min-width="150" />
            <el-table-column prop="ip_address" label="管理 IP" width="140" />
            <el-table-column prop="platform" label="平台" width="130" />
            <el-table-column label="类型" width="100">
              <template #default="{ row }">{{ row.config_type === 'startup' ? '启动配置' : '运行配置' }}</template>
            </el-table-column>
            <el-table-column prop="trigger" label="触发" width="100" />
            <el-table-column prop="timestamp" label="采集时间" width="190" />
            <el-table-column label="大小" width="100">
              <template #default="{ row }">{{ formatSize(row.size) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openContent(row)">查看</el-button>
                <el-button link type="primary" size="small" @click="download(row)">下载</el-button>
                <el-button v-if="canManage" link type="danger" size="small" @click="removeSnapshot(row)">删除</el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无配置快照" :image-size="80" />
            </template>
          </el-table>

          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="snapshotPage"
              v-model:page-size="snapshotPageSize"
              :total="snapshotTotal"
              :page-sizes="[10, 20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadSnapshots"
              @size-change="reloadSnapshots"
            />
          </div>
        </el-tab-pane>

        <el-tab-pane label="备份运行" name="runs">
          <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
            <div class="workbench-toolbar-left">
              <el-select v-model="runFilters.status" clearable placeholder="状态" style="width: 130px" @change="reloadRuns">
                <el-option label="排队中" value="queued" />
                <el-option label="运行中" value="running" />
                <el-option label="成功" value="completed" />
                <el-option label="部分失败" value="partial" />
                <el-option label="失败" value="failed" />
                <el-option label="已取消" value="cancelled" />
              </el-select>
              <el-button @click="reloadRuns">查询</el-button>
            </div>
          </div>

          <el-table v-loading="runLoading" :data="runs" stripe>
            <el-table-column prop="id" label="运行 ID" min-width="170" />
            <el-table-column prop="trigger" label="触发" width="100" />
            <el-table-column prop="author" label="执行人" width="120" />
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="runTag(row.status)">{{ runStatusLabel(row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="设备" width="170">
              <template #default="{ row }">{{ row.success_count }} 成功 / {{ row.failed_count }} 失败 / {{ row.skipped_count }} 跳过</template>
            </el-table-column>
            <el-table-column prop="started_at" label="开始时间" width="190" />
            <el-table-column prop="finished_at" label="结束时间" width="190" />
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" size="small" @click="openRun(row)">详情</el-button>
                <el-button
                  v-if="canBackup && ['queued', 'running'].includes(row.status)"
                  link
                  type="danger"
                  size="small"
                  @click="cancelRun(row)"
                >
                  取消
                </el-button>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无备份运行记录" :image-size="80" />
            </template>
          </el-table>

          <div class="workbench-pagination">
            <el-pagination
              v-model:current-page="runPage"
              v-model:page-size="runPageSize"
              :total="runTotal"
              :page-sizes="[10, 20, 50]"
              layout="total, sizes, prev, pager, next"
              @current-change="loadRuns"
              @size-change="reloadRuns"
            />
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>

    <el-dialog v-model="retention.visible" title="配置快照保留策略" width="480px">
      <div v-loading="retention.loading">
        <el-form label-width="130px">
          <el-form-item label="保留天数">
            <el-input-number v-model="retention.max_days" :min="1" :max="3650" style="width: 160px" />
            <span class="netops-stat-label" style="margin-left: 8px">超过天数的快照会被清理</span>
          </el-form-item>
          <el-form-item label="每设备保留份数">
            <el-input-number v-model="retention.max_per_device" :min="1" :max="5000" style="width: 160px" />
            <span class="netops-stat-label" style="margin-left: 8px">超出份数的旧快照会被清理</span>
          </el-form-item>
        </el-form>
        <div class="workbench-inline-tip">
          保留策略对后续备份的过期清理生效，不会立刻删除现有快照；单策略的 `retention_days` 仍可在策略内单独设置。
        </div>
      </div>
      <template #footer>
        <el-button @click="retention.visible = false">取消</el-button>
        <el-button type="primary" :loading="retention.saving" :disabled="retention.loading" @click="saveRetention">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="scheduleDialog.visible" title="配置备份调度" width="720px">
      <div v-loading="scheduleDialog.loading">
        <el-form label-width="110px">
          <el-form-item label="启用调度">
            <el-switch v-model="scheduleDialog.enabled" />
          </el-form-item>
          <el-form-item label="cron 表达式">
            <el-input v-model="scheduleDialog.cron" placeholder="0 2 * * *" maxlength="100" />
            <span class="netops-stat-label" style="margin-left: 8px">标准 5 段格式，按平台默认时区执行</span>
          </el-form-item>
        </el-form>
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="候选设备">{{ scheduleDialog.deviceCount }} 台</el-descriptions-item>
          <el-descriptions-item label="未来执行">{{ scheduleDialog.upcoming.length }} 次</el-descriptions-item>
        </el-descriptions>
        <div class="netops-overview-title" style="margin: 10px 0 8px">未来执行时间</div>
        <el-timeline v-if="scheduleDialog.upcoming.length">
          <el-timeline-item v-for="item in scheduleDialog.upcoming" :key="item" :timestamp="item" />
        </el-timeline>
        <el-empty v-else description="调度未启用或暂无执行时间" :image-size="50" />
        <div class="netops-overview-title" style="margin: 10px 0 8px">候选设备</div>
        <el-table v-if="scheduleDialog.devices.length" :data="scheduleDialog.devices" size="small" stripe max-height="260">
          <el-table-column prop="hostname" label="设备" min-width="140" />
          <el-table-column prop="ip_address" label="管理 IP" width="140" />
          <el-table-column prop="platform" label="平台" width="120" />
          <el-table-column prop="status" label="状态" width="90" />
        </el-table>
        <el-empty v-else description="没有可备份的在线设备" :image-size="50" />
      </div>
      <template #footer>
        <el-button @click="scheduleDialog.visible = false">取消</el-button>
        <el-button @click="loadSchedulePreview">刷新预览</el-button>
        <el-button type="primary" :loading="scheduleDialog.saving" :disabled="scheduleDialog.loading" @click="saveSchedule">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="contentVisible" :title="`配置内容 · ${contentMeta.hostname || ''}`" size="720px">
      <pre class="netops-config-content">{{ contentText }}</pre>
    </el-drawer>

    <el-drawer v-model="runVisible" :title="`备份运行 · ${currentRun.id || ''}`" size="760px">
      <el-descriptions :column="3" border size="small">
        <el-descriptions-item label="状态">{{ runStatusLabel(currentRun.status) }}</el-descriptions-item>
        <el-descriptions-item label="开始">{{ currentRun.started_at || '-' }}</el-descriptions-item>
        <el-descriptions-item label="结束">{{ currentRun.finished_at || '-' }}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="currentRun.devices || []" size="small" class="netops-run-devices">
        <el-table-column prop="hostname" label="设备" min-width="140" />
        <el-table-column prop="ip_address" label="管理 IP" width="130" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="reason" label="说明" min-width="180" show-overflow-tooltip />
        <el-table-column prop="duration_ms" label="耗时(ms)" width="100" />
      </el-table>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { DocumentCopy, RefreshRight, VideoPlay } from '@element-plus/icons-vue'
import {
  cancelBackupRun,
  deleteSnapshot,
  downloadSnapshot,
  getBackupCoverage,
  getBackupRun,
  getBackupStats,
  getConfigRetention,
  getConfigSchedule,
  getConfigSchedulePreview,
  getSnapshotContent,
  listBackupPolicies,
  listBackupRuns,
  listSnapshots,
  runBackupNow,
  updateConfigRetention,
  updateConfigSchedule,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canBackup = computed(() => authStore.hasPermission('netops.config.backup'))
const canManage = computed(() => authStore.hasPermission('netops.config.manage'))
const retention = reactive({ visible: false, loading: false, saving: false, max_days: 90, max_per_device: 30 })
const scheduleDialog = reactive({
  visible: false,
  loading: false,
  saving: false,
  enabled: true,
  cron: '0 2 * * *',
  upcoming: [],
  devices: [],
  deviceCount: 0,
})

const activeTab = ref('overview')
const loading = ref(false)
const running = ref(false)

const stats = ref({})
const statsLoading = ref(false)
const devicePage = ref(1)
const devicePageSize = ref(20)

const coverage = ref({})
const coverageLoading = ref(false)
const coveragePage = ref(1)
const coveragePageSize = ref(20)
const coverageFilters = ref({
  search: '',
  site_id: '',
  asset_type: '',
  device_category: '',
  device_role: '',
})

const hasCoverageFilters = computed(() => (
  Object.values(coverageFilters.value).some((value) => String(value || '').trim() !== '')
))

const snapshots = ref([])
const snapshotTotal = ref(0)
const snapshotPage = ref(1)
const snapshotPageSize = ref(20)
const snapshotLoading = ref(false)
const snapshotFilters = ref({ search: '', config_type: '' })

const runs = ref([])
const runTotal = ref(0)
const runPage = ref(1)
const runPageSize = ref(20)
const runLoading = ref(false)
const runFilters = ref({ status: '' })
const policyTotal = ref(0)

const contentVisible = ref(false)
const contentText = ref('')
const contentMeta = ref({})

const runVisible = ref(false)
const currentRun = ref({})

const todayCardClass = computed(() => {
  const today = stats.value.today || {}
  if (Number(today.failed || 0) > 0) return 'audit-card--danger'
  if (Number(today.total || 0) > 0) return 'audit-card--success'
  return ''
})

const RUN_STATUS = {
  queued: '排队中',
  running: '运行中',
  completed: '成功',
  partial: '部分失败',
  failed: '失败',
  cancelled: '已取消',
  skipped: '已跳过',
}

const runStatusLabel = (status) => RUN_STATUS[status] || status || '-'
const runTag = (status) => {
  if (status === 'completed') return 'success'
  if (status === 'failed') return 'danger'
  if (status === 'cancelled') return 'info'
  return 'warning'
}

function formatSize(size) {
  const value = Number(size || 0)
  if (!value) return '-'
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(2)} MB`
}

async function loadCoverage() {
  coverageLoading.value = true
  try {
    coverage.value = await getBackupCoverage({
      ...coverageFilters.value,
      page: coveragePage.value,
      page_size: coveragePageSize.value,
    })
  } finally {
    coverageLoading.value = false
  }
}

function reloadCoverage() {
  coveragePage.value = 1
  loadCoverage()
}

function resetCoverageFilters() {
  coverageFilters.value = {
    search: '',
    site_id: '',
    asset_type: '',
    device_category: '',
    device_role: '',
  }
  reloadCoverage()
}

function applyTreeBranch(node) {
  if (!node || node.kind === 'root') {
    resetCoverageFilters()
    return
  }
  coverageFilters.value = {
    ...coverageFilters.value,
    ...(node.branch || {}),
    search: '',
  }
  reloadCoverage()
}

async function loadSnapshots() {
  snapshotLoading.value = true
  try {
    const data = await listSnapshots({
      q: snapshotFilters.value.search,
      config_type: snapshotFilters.value.config_type,
      page: snapshotPage.value,
      page_size: snapshotPageSize.value,
    })
    snapshots.value = data?.items || []
    snapshotTotal.value = data?.total || 0
  } finally {
    snapshotLoading.value = false
  }
}

function reloadSnapshots() {
  snapshotPage.value = 1
  loadSnapshots()
}

async function loadRuns() {
  runLoading.value = true
  try {
    const data = await listBackupRuns({
      status: runFilters.value.status,
      page: runPage.value,
      page_size: runPageSize.value,
    })
    runs.value = data?.items || []
    runTotal.value = data?.total || 0
  } finally {
    runLoading.value = false
  }
}

function reloadRuns() {
  runPage.value = 1
  loadRuns()
}

async function loadSummary() {
  const data = await listBackupPolicies({ page: 1, page_size: 1 })
  policyTotal.value = data?.total || 0
}

async function loadStats() {
  statsLoading.value = true
  try {
    stats.value = await getBackupStats({
      device_limit: devicePageSize.value,
      device_offset: (devicePage.value - 1) * devicePageSize.value,
    })
  } finally {
    statsLoading.value = false
  }
}

function reloadStats() {
  devicePage.value = 1
  loadStats()
}

function switchTab(name) {
  activeTab.value = name
}

async function reloadAll() {
  loading.value = true
  try {
    await Promise.all([loadStats(), loadCoverage(), loadSnapshots(), loadRuns(), loadSummary()])
  } finally {
    loading.value = false
  }
}

async function runNow() {
  await ElMessageBox.confirm('将立即备份所有在线网络设备，可能持续数分钟，确认开始？', '立即备份', { type: 'warning' })
  running.value = true
  try {
    const data = await runBackupNow()
    ElMessage.success(`备份已进入队列：${data?.run_id || ''}`)
    setTimeout(() => {
      loadRuns()
      loadStats()
      loadCoverage()
    }, 1500)
  } finally {
    running.value = false
  }
}

async function cancelRun(row) {
  await ElMessageBox.confirm(
    `确认取消备份「${row.id}」？排队中的记录立即取消，运行中的记录会在当前执行结束后停止。`,
    '取消备份',
    { type: 'warning' },
  )
  const result = await cancelBackupRun(row.id)
  ElMessage.success(result?.status === 'cancelling' ? '已登记取消请求' : '备份已取消')
  await Promise.all([loadRuns(), loadStats()])
}

async function openContent(row) {
  const data = await getSnapshotContent(row.id)
  contentText.value = data?.content || ''
  contentMeta.value = data || {}
  contentVisible.value = true
}

async function download(row) {
  const blob = await downloadSnapshot(row.id)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${row.hostname || 'config'}_${row.timestamp || row.id}.cfg`
  link.click()
  URL.revokeObjectURL(url)
}

async function removeSnapshot(row) {
  await ElMessageBox.confirm(`确认删除「${row.hostname}」的配置快照？`, '删除快照', { type: 'warning' })
  await deleteSnapshot(row.id)
  ElMessage.success('快照已删除')
  await Promise.all([loadSnapshots(), loadStats()])
}

async function openRun(row) {
  currentRun.value = await getBackupRun(row.id)
  runVisible.value = true
}

async function loadSchedulePreview() {
  try {
    const data = await getConfigSchedulePreview({ n: 10 })
    scheduleDialog.upcoming = data?.upcoming || []
    scheduleDialog.devices = data?.devices || []
    scheduleDialog.deviceCount = data?.device_count || 0
  } catch (error) {
    ElMessage.error(retentionError(error, '加载调度预览失败'))
  }
}

async function openSchedule() {
  scheduleDialog.visible = true
  scheduleDialog.loading = true
  try {
    const data = await getConfigSchedule()
    scheduleDialog.enabled = data?.enabled !== false
    scheduleDialog.cron = data?.cron || '0 2 * * *'
    await loadSchedulePreview()
  } catch (error) {
    ElMessage.error(retentionError(error, '加载备份调度失败'))
  } finally {
    scheduleDialog.loading = false
  }
}

async function saveSchedule() {
  if (!String(scheduleDialog.cron || '').trim()) {
    ElMessage.warning('cron 表达式不能为空')
    return
  }
  scheduleDialog.saving = true
  try {
    const data = await updateConfigSchedule({
      enabled: scheduleDialog.enabled,
      cron: String(scheduleDialog.cron).trim(),
    })
    scheduleDialog.enabled = data?.enabled !== false
    scheduleDialog.cron = data?.cron || scheduleDialog.cron
    ElMessage.success('备份调度已保存')
    await loadSchedulePreview()
  } catch (error) {
    ElMessage.error(retentionError(error, '保存备份调度失败'))
  } finally {
    scheduleDialog.saving = false
  }
}

function retentionError(error, fallback) {
  const data = error?.response?.data
  if (typeof data === 'string' && data) return data
  if (data?.detail) return data.detail
  return fallback
}

async function openRetention() {
  retention.visible = true
  retention.loading = true
  try {
    const data = await getConfigRetention()
    retention.max_days = data?.max_days || 90
    retention.max_per_device = data?.max_per_device || 30
  } catch (error) {
    ElMessage.error(retentionError(error, '加载保留策略失败'))
  } finally {
    retention.loading = false
  }
}

async function saveRetention() {
  if (!Number.isInteger(retention.max_days) || retention.max_days < 1 || retention.max_days > 3650) {
    ElMessage.warning('保留天数必须是 1–3650 的整数')
    return
  }
  if (!Number.isInteger(retention.max_per_device) || retention.max_per_device < 1 || retention.max_per_device > 5000) {
    ElMessage.warning('每设备保留份数必须是 1–5000 的整数')
    return
  }
  retention.saving = true
  try {
    const data = await updateConfigRetention({
      max_days: retention.max_days,
      max_per_device: retention.max_per_device,
    })
    retention.max_days = data?.max_days || retention.max_days
    retention.max_per_device = data?.max_per_device || retention.max_per_device
    ElMessage.success('保留策略已保存')
    retention.visible = false
  } catch (error) {
    ElMessage.error(retentionError(error, '保存保留策略失败'))
  } finally {
    retention.saving = false
  }
}

onMounted(reloadAll)
</script>

<style scoped>
.netops-stats-row {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 14px;
}

.netops-stat {
  padding: 12px 14px;
  border-radius: 12px;
  border: 1px solid rgba(148, 163, 184, 0.16);
  background: linear-gradient(180deg, rgba(248, 250, 252, 0.9) 0%, #ffffff 100%);
}

.netops-stat-label {
  color: #64748b;
  font-size: 12px;
}

.netops-stat-value {
  margin-top: 4px;
  color: #0f172a;
  font-size: 20px;
  font-weight: 600;
}

.netops-stat-value--danger {
  color: #dc2626;
}

.netops-overview-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 6px;
}

.netops-overview-panel {
  min-width: 0;
}

.netops-overview-title {
  margin-bottom: 8px;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
}

.netops-overview-title--section {
  margin-top: 16px;
}

@media (max-width: 1100px) {
  .netops-stats-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .netops-overview-grid {
    grid-template-columns: 1fr;
  }

  .netops-coverage-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .netops-stats-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.netops-config-content {
  margin: 0;
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: calc(100vh - 160px);
  overflow: auto;
}

.netops-run-devices {
  margin-top: 14px;
}

.netops-stats-row--coverage {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  max-width: 640px;
}

.netops-coverage-grid {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 14px;
  align-items: start;
}

.netops-coverage-tree {
  min-width: 0;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid rgba(148, 163, 184, 0.16);
  background: linear-gradient(180deg, rgba(248, 250, 252, 0.9) 0%, #ffffff 100%);
}

.netops-coverage-main {
  min-width: 0;
}

.netops-tree-node {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding-right: 4px;
}

.netops-tree-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.netops-tree-count {
  color: #64748b;
  font-size: 12px;
}

</style>