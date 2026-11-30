<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Promotion /></el-icon></span>
          <h2>网络运维平台</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ modules.length }}</div>
        <div class="stat-label">已启用模块</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="databaseReady ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ databaseReady ? '就绪' : '未就绪' }}</div>
        <div class="stat-label">nexora 数据库</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action">
        <div class="stat-value">{{ tableCount }}</div>
        <div class="stat-label">已建数据表</div>
      </button>
      <button type="button" class="audit-card audit-card--inline audit-card--action" :class="missingExtensions.length ? 'audit-card--danger' : 'audit-card--success'">
        <div class="stat-value">{{ missingExtensions.length ? '缺 ' + missingExtensions.length : '就绪' }}</div>
        <div class="stat-label">数据库扩展</div>
      </button>
    </div>

    <div class="netops-hint-strip">
      <span class="netops-hint-dot"></span>
      网络运维功能由 NEXORA 完整迁移吸收而来，与平台共用一套账号、权限与审计；当前处于 Wave 0 底座阶段。
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">吸收进度</span>
          <span class="toolbar-desc">后台作业与调度进程随镜像启动，模块开关由 NETOPS_MODULES 控制。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">刷新状态</el-button>
        </div>
      </div>

      <el-table :data="rows" stripe class="netops-wave-table">
        <el-table-column prop="wave" label="波次" width="110" />
        <el-table-column prop="scope" label="范围" min-width="220" />
        <el-table-column prop="state" label="状态" width="120">
          <template #default="{ row }">
            <span class="netops-state" :class="row.stateClass">{{ row.state }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="detail" label="说明" min-width="320" />
      </el-table>

      <div v-if="databaseError" class="netops-error">
        数据库检查失败：{{ databaseError }}
      </div>
      <div v-if="missingTables.length" class="netops-error">
        缺少数据表：{{ missingTables.join('、') }}。请先执行 netops schema 快照迁移。
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { getNetopsStatus } from '@/api/modules/netops'

const loading = ref(false)
const status = ref({ modules: [], database: {} })

const modules = computed(() => status.value.modules || [])
const databaseReady = computed(() => Boolean(status.value.database?.ready))
const databaseError = computed(() => status.value.database?.error || '')
const tableCount = computed(() => status.value.database?.table_count ?? 0)
const missingTables = computed(() => status.value.database?.missing_tables || [])
const missingExtensions = computed(() => status.value.database?.missing_extensions || [])

const moduleOn = (code) => modules.value.includes(code)

const rows = computed(() => [
  {
    wave: 'Wave 0',
    scope: '吸收底座',
    state: '已接入',
    stateClass: 'is-ready',
    detail: '双库与迁移路由、用户/审计桥、DRF 适配层、后台 worker 与调度进程',
  },
  {
    wave: 'Wave 1',
    scope: '凭据 + 网络设备 + 配置管理',
    state: moduleOn('inventory') || moduleOn('config') ? '已开启' : '待开启',
    stateClass: moduleOn('inventory') || moduleOn('config') ? 'is-ready' : 'is-pending',
    detail: 'NETOPS_MODULES=core,inventory,config 后开放菜单与页面',
  },
  {
    wave: 'Wave 2',
    scope: '配置 Diff、漂移、模板与搜索',
    state: '未开始',
    stateClass: 'is-pending',
    detail: '依赖 Wave 1 的快照与索引',
  },
  {
    wave: 'Wave 3–9',
    scope: '监控、CMDB/IPAM、自动化、工单、PAM、报表与 AI',
    state: '未开始',
    stateClass: 'is-pending',
    detail: '按波次启动前重新细化范围与验收',
  },
])

async function load() {
  loading.value = true
  try {
    const { data } = await getNetopsStatus()
    status.value = data || { modules: [], database: {} }
  } catch (error) {
    status.value = {
      modules: [],
      database: {
        ready: false,
        error: error?.response?.data?.detail || error?.message || '状态接口不可用',
      },
    }
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.netops-hint-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 13px;
}

.netops-hint-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--el-color-primary);
  flex: none;
}

.netops-state {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
}

.netops-state.is-ready {
  color: var(--el-color-success);
  background: var(--el-color-success-light-9);
}

.netops-state.is-pending {
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-light);
}

.netops-error {
  margin-top: 12px;
  font-size: 13px;
  color: var(--el-color-danger);
}
</style>