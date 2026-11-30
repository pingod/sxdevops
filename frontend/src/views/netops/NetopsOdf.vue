<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Cpu /></el-icon></span>
          <h2>ODF 光配</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_frames || 0 }}</div>
        <div class="stat-label">配线架</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ stats.total_cores || 0 }}</div>
        <div class="stat-label">总芯数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--success">
        <div class="stat-value">{{ stats.occupied_cores || 0 }}</div>
        <div class="stat-label">占用芯数</div>
      </div>
      <div class="audit-card audit-card--inline audit-card--warning">
        <div class="stat-value">{{ stats.utilization_pct || 0 }}%</div>
        <div class="stat-label">利用率</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">配线架清单</span>
          <span class="toolbar-desc">托盘与端子按芯管理；占用、预留与故障芯数来自端子状态。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading.frames" @click="loadAll">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="canManage" type="primary" @click="openDialog()">新建 ODF</el-button>
        </div>
      </div>

      <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
        <div class="workbench-toolbar-left">
          <el-input v-model="filters.q" clearable placeholder="搜索名称 / 编码 / 机房" style="width: 240px" @keyup.enter="loadFrames" />
          <el-select v-model="filters.site_id" clearable filterable placeholder="站点" style="width: 180px">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
          <el-button type="primary" @click="loadFrames">查询</el-button>
        </div>
      </div>

      <el-table v-loading="loading.frames" :data="frames" stripe @row-click="openDetail">
        <el-table-column label="配线架" min-width="220">
          <template #default="{ row }">
            <div class="netops-device-cell">
              <span class="netops-device-name">{{ row.name }}</span>
              <span class="netops-device-sub">{{ row.frame_code || row.id }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="站点" min-width="150">
          <template #default="{ row }">{{ row.site_name || row.site_code || '-' }}</template>
        </el-table-column>
        <el-table-column label="位置" min-width="150">
          <template #default="{ row }">{{ [row.floor, row.room, row.row].filter(Boolean).join(' / ') || '-' }}</template>
        </el-table-column>
        <el-table-column label="托盘 / 芯数" width="160">
          <template #default="{ row }">{{ row.tray_count || 0 }} 盘 / {{ row.total_cores || 0 }} 芯</template>
        </el-table-column>
        <el-table-column label="使用" width="180">
          <template #default="{ row }">
            <el-progress :percentage="Math.min(100, Number(row.utilization_pct || 0))" :stroke-width="8" />
            <span class="netops-device-sub">占用 {{ row.occupied_cores || 0 }} · 预留 {{ row.reserved_cores || 0 }} · 故障 {{ row.fault_cores || 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'active' ? 'success' : 'info'">{{ row.status || '-' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click.stop="openDetail(row)">端子</el-button>
            <el-button v-if="canManage" link type="primary" size="small" @click.stop="openDialog(row)">编辑</el-button>
            <el-button v-if="canManage" link type="danger" size="small" @click.stop="removeFrame(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty><el-empty description="暂无 ODF 配线架" :image-size="80" /></template>
      </el-table>

      <div class="netops-pagination">
        <el-pagination v-model:current-page="filters.page" v-model:page-size="filters.page_size" :total="frameTotal" :page-sizes="[20, 50, 100]" layout="total, sizes, prev, pager, next" @current-change="loadFrames" @size-change="loadFrames" />
      </div>
    </div>

    <el-dialog v-model="dialog.visible" :title="dialog.id ? '编辑 ODF' : '新建 ODF'" width="620px">
      <el-form label-width="110px">
        <el-form-item label="名称"><el-input v-model="dialog.form.name" /></el-form-item>
        <el-form-item label="配线架编码"><el-input v-model="dialog.form.frame_code" placeholder="留空自动生成" /></el-form-item>
        <el-form-item label="所属站点">
          <el-select v-model="dialog.form.site_id" clearable filterable style="width: 100%">
            <el-option v-for="item in sites" :key="item.id" :label="item.site_name" :value="item.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="楼层"><el-input v-model="dialog.form.floor" /></el-form-item>
        <el-form-item label="机房"><el-input v-model="dialog.form.room" /></el-form-item>
        <el-form-item label="列"><el-input v-model="dialog.form.row" /></el-form-item>
        <el-form-item label="厂商 / 型号">
          <div class="netops-form-pair">
            <el-input v-model="dialog.form.vendor" placeholder="厂商" />
            <el-input v-model="dialog.form.model" placeholder="型号" />
          </div>
        </el-form-item>
        <el-form-item v-if="!dialog.id" label="托盘 / 每盘端口">
          <div class="netops-form-pair">
            <el-input-number v-model="dialog.form.tray_count" :min="1" :max="24" />
            <el-input-number v-model="dialog.form.ports_per_tray" :min="12" :max="96" :step="12" />
          </div>
        </el-form-item>
        <el-form-item label="接口 / 光纤">
          <div class="netops-form-pair">
            <el-input v-model="dialog.form.connector_type" placeholder="LC/UPC" />
            <el-input v-model="dialog.form.fiber_mode" placeholder="OS2" />
          </div>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="dialog.form.status" style="width: 100%">
            <el-option label="启用" value="active" />
            <el-option label="停用" value="inactive" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="dialog.form.remarks" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="dialog.saving" @click="saveFrame">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detail.visible" :title="`ODF 端子 · ${detail.frame?.name || ''}`" size="70%">
      <div v-loading="detail.loading">
        <template v-if="detail.frame">
          <el-descriptions :column="4" border size="small">
            <el-descriptions-item label="编码">{{ detail.frame.frame_code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="站点">{{ detail.frame.site_name || detail.frame.site_code || '-' }}</el-descriptions-item>
            <el-descriptions-item label="总芯数">{{ detail.frame.total_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="利用率">{{ detail.frame.utilization_pct || 0 }}%</el-descriptions-item>
            <el-descriptions-item label="占用">{{ detail.frame.occupied_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="预留">{{ detail.frame.reserved_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="故障">{{ detail.frame.fault_cores || 0 }}</el-descriptions-item>
            <el-descriptions-item label="空闲">{{ detail.frame.idle_cores || 0 }}</el-descriptions-item>
          </el-descriptions>

          <h4 class="netops-drawer-title">熔配盘</h4>
          <el-table :data="detail.frame.trays || []" size="small" stripe>
            <el-table-column type="expand">
              <template #default="{ row }">
                <div class="netops-port-grid">
                  <span
                    v-for="port in row.ports || []"
                    :key="port.port_code"
                    class="netops-port"
                    :class="`netops-port--${port.status}`"
                    :title="portTooltip(port)"
                  >
                    {{ port.port_no }}
                  </span>
                </div>
              </template>
            </el-table-column>
            <el-table-column prop="tray_code" label="托盘" width="100" />
            <el-table-column prop="label" label="标签" min-width="140" />
            <el-table-column prop="fiber_mode" label="光纤" width="90" />
            <el-table-column prop="connector_type" label="接口" width="110" />
            <el-table-column label="占用 / 预留 / 故障" width="170">
              <template #default="{ row }">{{ row.occupied_count || 0 }} / {{ row.reserved_count || 0 }} / {{ row.fault_count || 0 }}</template>
            </el-table-column>
            <el-table-column prop="idle_count" label="空闲" width="80" />
            <template #empty><el-empty description="暂无托盘" :image-size="70" /></template>
          </el-table>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, RefreshRight } from '@element-plus/icons-vue'
import {
  createOdfFrame,
  deleteOdfFrame,
  getOdfFrame,
  getOdfStats,
  listCmdbSites,
  listOdfFrames,
  updateOdfFrame,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canManage = computed(() => authStore.hasPermission('netops.cmdb.manage'))

const loading = reactive({ frames: false })
const frames = ref([])
const frameTotal = ref(0)
const sites = ref([])
const stats = ref({})
const filters = reactive({ q: '', site_id: '', page: 1, page_size: 50 })
const dialog = reactive({ visible: false, id: '', saving: false, form: {} })
const detail = reactive({ visible: false, loading: false, frame: null })

function errorMessage(error, fallback) {
  return error?.response?.data?.detail || fallback
}

function portTooltip(port) {
  const parts = [port.port_code, port.status]
  if (port.cable_tag) parts.push(`缆标 ${port.cable_tag}`)
  if (port.a_device_name) parts.push(`A: ${port.a_device_name} ${port.a_interface_name || ''}`)
  if (port.z_peer_label) parts.push(`Z: ${port.z_peer_label}`)
  return parts.filter(Boolean).join(' · ')
}

async function loadFrames() {
  loading.frames = true
  try {
    const params = { ...filters }
    if (!params.site_id) delete params.site_id
    const { data } = await listOdfFrames(params)
    frames.value = data?.items || []
    frameTotal.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ODF 列表失败'))
  } finally {
    loading.frames = false
  }
}

async function loadAll() {
  await Promise.all([loadFrames(), loadStats()])
}

async function loadStats() {
  try {
    const { data } = await getOdfStats()
    stats.value = data || {}
  } catch {
    // 统计失败不影响列表。
  }
}

async function loadSites() {
  try {
    const { data } = await listCmdbSites({ page: 1, page_size: 200 })
    sites.value = data?.items || []
  } catch {
    // 站点下拉失败不阻塞列表。
  }
}

function openDialog(row = null) {
  dialog.id = row?.id || ''
  dialog.form = {
    name: row?.name || '',
    frame_code: row?.frame_code || '',
    site_id: row?.site_id || '',
    floor: row?.floor || '',
    room: row?.room || '',
    row: row?.row || '',
    vendor: row?.vendor || 'Huawei',
    model: row?.model || 'GPX147-576F',
    tray_count: row?.tray_count || 12,
    ports_per_tray: row?.ports_per_tray || 48,
    connector_type: row?.connector_type || 'LC/UPC',
    fiber_mode: row?.fiber_mode || 'OS2',
    status: row?.status || 'active',
    remarks: row?.remarks || '',
  }
  dialog.visible = true
}

async function saveFrame() {
  if (!dialog.form.name) return ElMessage.warning('请填写 ODF 名称')
  dialog.saving = true
  try {
    const payload = { ...dialog.form }
    if (!payload.site_id) delete payload.site_id
    if (dialog.id) {
      delete payload.tray_count
      delete payload.ports_per_tray
      await updateOdfFrame(dialog.id, payload)
    } else {
      await createOdfFrame(payload)
    }
    ElMessage.success('ODF 已保存')
    dialog.visible = false
    await loadAll()
  } catch (error) {
    ElMessage.error(errorMessage(error, '保存 ODF 失败'))
  } finally {
    dialog.saving = false
  }
}

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.frame = row
  try {
    const { data } = await getOdfFrame(row.id)
    detail.frame = data
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载 ODF 端子失败'))
  } finally {
    detail.loading = false
  }
}

async function removeFrame(row) {
  try {
    await ElMessageBox.confirm(`确认删除 ODF「${row.name}」？`, '删除 ODF', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteOdfFrame(row.id)
    ElMessage.success('ODF 已删除')
    await loadAll()
  } catch (error) {
    if (error?.response?.status === 400) {
      try {
        await ElMessageBox.confirm(
          errorMessage(error, '该 ODF 仍有在用端子，是否强制删除？'),
          '强制删除 ODF',
          { type: 'warning', confirmButtonText: '强制删除' },
        )
      } catch {
        return
      }
      try {
        await deleteOdfFrame(row.id, { force: true })
        ElMessage.success('ODF 已强制删除')
        await loadAll()
      } catch (forceError) {
        ElMessage.error(errorMessage(forceError, '强制删除 ODF 失败'))
      }
      return
    }
    ElMessage.error(errorMessage(error, '删除 ODF 失败'))
  }
}

onMounted(async () => {
  await Promise.all([loadSites(), loadAll()])
})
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

.netops-form-pair {
  display: flex;
  gap: 8px;
  width: 100%;
}

.netops-drawer-title {
  margin: 20px 0 12px;
}

.netops-port-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 8px 16px;
}

.netops-port {
  align-items: center;
  background: var(--el-fill-color-light);
  border-radius: 3px;
  color: var(--el-text-color-secondary);
  display: inline-flex;
  font-size: 11px;
  height: 22px;
  justify-content: center;
  width: 28px;
}

.netops-port--occupied {
  background: var(--el-color-success-light-7);
  color: var(--el-color-success-dark-2);
}

.netops-port--reserved {
  background: var(--el-color-warning-light-7);
  color: var(--el-color-warning-dark-2);
}

.netops-port--fault {
  background: var(--el-color-danger-light-7);
  color: var(--el-color-danger-dark-2);
}

.netops-pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>