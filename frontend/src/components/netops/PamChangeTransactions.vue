<template>
  <div class="pam-change-transactions">
    <div class="workbench-toolbar workbench-toolbar--history release-filter-bar">
      <div class="workbench-toolbar-left">
        <el-input
          v-model="filters.keyword"
          clearable
          placeholder="搜索工单 / 目标 / 创建人"
          style="width: 220px"
          @keyup.enter="resetList"
        />
        <el-select v-model="filters.state" clearable placeholder="状态" style="width: 140px" @change="resetList">
          <el-option v-for="(label, value) in STATE_LABELS" :key="value" :label="label" :value="value" />
        </el-select>
        <el-button type="primary" @click="resetList">查询</el-button>
        <el-button :loading="loading.list" @click="loadList">刷新</el-button>
        <el-button v-if="canOperate" type="primary" plain @click="openCreateDialog">新建变更事务</el-button>
        <span class="pam-change-hint">
          变更事务记录变更目标、风险等级与回滚检查点；检查点健康校验失败会把回滚状态置为已请求，但不自动执行回滚。
        </span>
      </div>
    </div>

    <el-table v-loading="loading.list" :data="rows" stripe>
      <el-table-column label="事务" min-width="240">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.id }}</span>
            <span class="netops-device-sub">{{ row.ticket_id || '未关联工单' }} · {{ row.created_by || '-' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="目标" min-width="180">
        <template #default="{ row }">
          <div class="netops-device-cell">
            <span class="netops-device-name">{{ row.target_name || row.device_id || '-' }}</span>
            <span class="netops-device-sub">{{ row.target_type || 'device' }}{{ row.session_id ? ` · 会话 ${row.session_id}` : '' }}</span>
          </div>
        </template>
      </el-table-column>
      <el-table-column label="风险" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="riskTagType(row.risk_level)" effect="plain">{{ row.risk_level || '-' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="150">
        <template #default="{ row }">
          <el-tag size="small" :type="stateTagType(row.state)">{{ stateLabel(row.state) }}</el-tag>
          <div class="netops-device-sub">
            校验 {{ verifyLabel(row.verification_state) }} · 回滚 {{ rollbackLabel(row.rollback_state) }}
          </div>
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="170">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" size="small" @click="openDetail(row)">检查点</el-button>
        </template>
      </el-table-column>
      <template #empty><el-empty description="暂无变更事务" :image-size="80" /></template>
    </el-table>

    <div class="netops-pagination">
      <el-pagination
        v-model:current-page="filters.page"
        v-model:page-size="filters.page_size"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        @current-change="loadList"
        @size-change="resetList"
      />
    </div>

    <el-dialog v-model="createDialog.visible" title="新建变更事务" width="640px" destroy-on-close>
      <el-form label-width="96px" :model="createDialog.form">
        <el-form-item label="变更目标">
          <el-input v-model="createDialog.form.target_name" placeholder="例如核心交换机主机名" />
        </el-form-item>
        <el-form-item label="目标类型">
          <el-select v-model="createDialog.form.target_type" style="width: 180px">
            <el-option label="设备" value="device" />
            <el-option label="接口" value="interface" />
            <el-option label="前缀" value="prefix" />
          </el-select>
        </el-form-item>
        <el-form-item label="设备 ID">
          <el-input v-model="createDialog.form.device_id" placeholder="可选，关联设备台账 ID" />
        </el-form-item>
        <el-form-item label="会话 ID">
          <el-input v-model="createDialog.form.session_id" placeholder="可选，关联 PAM 会话 ID" />
        </el-form-item>
        <el-form-item label="工单号">
          <el-input v-model="createDialog.form.ticket_id" placeholder="可选，变更工单号" />
        </el-form-item>
        <el-form-item label="风险等级">
          <el-select v-model="createDialog.form.risk_level" style="width: 120px">
            <el-option v-for="level in RISK_LEVELS" :key="level" :label="level" :value="level" />
          </el-select>
        </el-form-item>
        <el-form-item label="提交模型">
          <el-select v-model="createDialog.form.commit_model" style="width: 160px">
            <el-option label="直接提交" value="direct" />
            <el-option label="分阶段" value="staged" />
            <el-option label="灰度" value="canary" />
          </el-select>
        </el-form-item>
        <el-form-item label="变更说明">
          <el-input v-model="createDialog.diffText" type="textarea" :rows="3" placeholder='JSON 对象，例如 {"summary": "调整 ACL 策略"}' />
        </el-form-item>
        <el-form-item label="回滚计划">
          <el-input v-model="createDialog.rollbackText" type="textarea" :rows="3" placeholder='JSON 对象，例如 {"plan": "恢复上一版配置"}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="createDialog.saving" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="detail.visible" :title="`变更事务 · ${detail.transaction?.id || ''}`" size="58%">
      <div v-loading="detail.loading">
        <template v-if="detail.transaction">
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="状态">
              <el-tag size="small" :type="stateTagType(detail.transaction.state)">{{ stateLabel(detail.transaction.state) }}</el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="风险">{{ detail.transaction.risk_level || '-' }}</el-descriptions-item>
            <el-descriptions-item label="目标">
              {{ detail.transaction.target_name || detail.transaction.device_id || '-' }}
            </el-descriptions-item>
            <el-descriptions-item label="工单">{{ detail.transaction.ticket_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建人">{{ detail.transaction.created_by || '-' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ formatTime(detail.transaction.created_at) }}</el-descriptions-item>
            <el-descriptions-item label="校验 / 回滚" :span="2">
              校验 {{ verifyLabel(detail.transaction.verification_state) }}
              · 回滚 {{ rollbackLabel(detail.transaction.rollback_state) }}
            </el-descriptions-item>
          </el-descriptions>

          <div class="pam-change-plan">
            <div>
              <span class="pam-change-plan-label">变更说明</span>
              <pre>{{ formatJson(detail.transaction.diff) }}</pre>
            </div>
            <div>
              <span class="pam-change-plan-label">回滚计划</span>
              <pre>{{ formatJson(detail.transaction.rollback_plan) }}</pre>
            </div>
          </div>

          <div class="pam-change-checkpoint-head">
            <span class="toolbar-title">回滚检查点</span>
            <el-button v-if="canOperate" type="primary" plain size="small" @click="openCheckpointDialog">
              新增检查点
            </el-button>
          </div>
          <el-table :data="detail.transaction.checkpoints || []" stripe>
            <el-table-column label="检查点" min-width="200">
              <template #default="{ row }">
                <div class="netops-device-cell">
                  <span class="netops-device-name">{{ row.id }}</span>
                  <span class="netops-device-sub">{{ checkpointLabel(row.checkpoint_type) }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column label="健康" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="healthTagType(row.health_state)" effect="plain">
                  {{ row.health_state || 'UNKNOWN' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="校验" width="110">
              <template #default="{ row }">{{ verifyLabel(row.verification_state) }}</template>
            </el-table-column>
            <el-table-column label="回滚" width="110">
              <template #default="{ row }">{{ rollbackLabel(row.rollback_state) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="{ row }">
                <el-button v-if="canOperate" link type="primary" size="small" @click="openVerifyDialog(row)">
                  校验
                </el-button>
              </template>
            </el-table-column>
            <template #empty><el-empty description="暂无检查点" :image-size="60" /></template>
          </el-table>
        </template>
      </div>
    </el-drawer>

    <el-dialog v-model="checkpointDialog.visible" title="新增回滚检查点" width="520px" destroy-on-close>
      <el-form label-width="96px">
        <el-form-item label="检查点类型">
          <el-select v-model="checkpointDialog.form.checkpoint_type" style="width: 180px">
            <el-option label="变更前" value="pre_change" />
            <el-option label="变更后" value="post_change" />
            <el-option label="健康检查" value="health_check" />
          </el-select>
        </el-form-item>
        <el-form-item label="设备 ID">
          <el-input v-model="checkpointDialog.form.device_id" placeholder="可选，默认沿用事务设备" />
        </el-form-item>
        <el-form-item label="快照 ID">
          <el-input v-model="checkpointDialog.form.snapshot_id" placeholder="可选，关联配置快照 ID" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="checkpointDialog.detailsText" type="textarea" :rows="3" placeholder='JSON 对象，例如 {"note": "变更前基线"}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="checkpointDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="checkpointDialog.saving" @click="submitCheckpoint">创建</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="verifyDialog.visible" title="校验回滚检查点" width="480px" destroy-on-close>
      <el-form label-width="90px">
        <el-form-item label="健康状态">
          <el-select v-model="verifyDialog.form.health_state" style="width: 160px">
            <el-option v-for="state in HEALTH_STATES" :key="state" :label="state" :value="state" />
          </el-select>
        </el-form-item>
        <el-form-item label="校验结果">
          <el-switch v-model="verifyDialog.form.passed" active-text="通过" inactive-text="失败" />
        </el-form-item>
        <el-form-item label="说明">
          <el-input v-model="verifyDialog.detailsText" type="textarea" :rows="3" placeholder='JSON 对象，例如 {"probe": "gateway ping"}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="verifyDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="verifyDialog.saving" @click="submitVerify">提交校验</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  createPamChangeTransaction,
  createPamRollbackCheckpoint,
  getPamChangeTransaction,
  listPamChangeTransactions,
  verifyPamRollbackCheckpoint,
} from '@/api/modules/netops'
import { useAuthStore } from '@/stores/auth'

const authStore = useAuthStore()
const canOperate = computed(() => authStore.hasPermission('netops.pam.operate'))

const STATE_LABELS = {
  draft: '草稿',
  executing: '执行中',
  verifying: '校验中',
  completed: '已完成',
  rolled_back: '已回滚',
  cancelled: '已取消',
}
const RISK_LEVELS = ['L1', 'L2', 'L3', 'L4']
const HEALTH_STATES = ['UP', 'DEGRADED', 'DOWN', 'UNKNOWN']
const CHECKPOINT_LABELS = {
  pre_change: '变更前检查点',
  post_change: '变更后检查点',
  health_check: '健康检查点',
}
const VERIFY_LABELS = { pending: '待校验', passed: '通过', failed: '失败' }
const ROLLBACK_LABELS = { not_requested: '未请求', requested: '已请求', completed: '已完成' }

const filters = reactive({ keyword: '', state: '', page: 1, page_size: 20 })
const rows = ref([])
const total = ref(0)
const loading = reactive({ list: false })

const createDialog = reactive({
  visible: false,
  saving: false,
  diffText: '',
  rollbackText: '',
  form: defaultTransactionForm(),
})
const detail = reactive({ visible: false, loading: false, transaction: null })
const checkpointDialog = reactive({
  visible: false,
  saving: false,
  detailsText: '',
  form: { checkpoint_type: 'pre_change', device_id: '', snapshot_id: '' },
})
const verifyDialog = reactive({
  visible: false,
  saving: false,
  checkpoint: null,
  detailsText: '',
  form: { health_state: 'UP', passed: true },
})

function defaultTransactionForm() {
  return {
    target_name: '',
    target_type: 'device',
    device_id: '',
    session_id: '',
    ticket_id: '',
    risk_level: 'L3',
    commit_model: 'direct',
  }
}

function parseJson(text, label) {
  const value = String(text || '').trim()
  if (!value) return {}
  let parsed
  try {
    parsed = JSON.parse(value)
  } catch {
    throw new Error(`${label}不是合法 JSON`)
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error(`${label}必须是 JSON 对象`)
  }
  return parsed
}

async function loadList() {
  loading.list = true
  try {
    const data = await listPamChangeTransactions({
      keyword: filters.keyword,
      state: filters.state,
      page: filters.page,
      page_size: filters.page_size,
    })
    rows.value = data?.items || []
    total.value = data?.total || 0
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载变更事务失败'))
  } finally {
    loading.list = false
  }
}

function resetList() {
  filters.page = 1
  loadList()
}

function openCreateDialog() {
  createDialog.form = defaultTransactionForm()
  createDialog.diffText = ''
  createDialog.rollbackText = ''
  createDialog.visible = true
}

async function submitCreate() {
  let diff
  let rollbackPlan
  try {
    diff = parseJson(createDialog.diffText, '变更说明')
    rollbackPlan = parseJson(createDialog.rollbackText, '回滚计划')
  } catch (error) {
    ElMessage.warning(error.message)
    return
  }
  createDialog.saving = true
  try {
    const payload = await createPamChangeTransaction({ ...createDialog.form, diff, rollback_plan: rollbackPlan })
    ElMessage.success(`变更事务 ${payload?.id || ''} 已创建`)
    createDialog.visible = false
    await loadList()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建变更事务失败'))
  } finally {
    createDialog.saving = false
  }
}

async function openDetail(row) {
  detail.visible = true
  detail.loading = true
  detail.transaction = null
  try {
    detail.transaction = await getPamChangeTransaction(row.id)
  } catch (error) {
    ElMessage.error(errorMessage(error, '加载变更事务失败'))
  } finally {
    detail.loading = false
  }
}

function openCheckpointDialog() {
  checkpointDialog.form = { checkpoint_type: 'pre_change', device_id: '', snapshot_id: '' }
  checkpointDialog.detailsText = ''
  checkpointDialog.visible = true
}

async function submitCheckpoint() {
  let details
  try {
    details = parseJson(checkpointDialog.detailsText, '检查点说明')
  } catch (error) {
    ElMessage.warning(error.message)
    return
  }
  checkpointDialog.saving = true
  try {
    await createPamRollbackCheckpoint(detail.transaction.id, {
      ...checkpointDialog.form,
      details,
    })
    ElMessage.success('检查点已创建')
    checkpointDialog.visible = false
    await refreshDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error, '创建检查点失败'))
  } finally {
    checkpointDialog.saving = false
  }
}

function openVerifyDialog(row) {
  verifyDialog.checkpoint = row
  verifyDialog.form = { health_state: 'UP', passed: true }
  verifyDialog.detailsText = ''
  verifyDialog.visible = true
}

async function submitVerify() {
  let details
  try {
    details = parseJson(verifyDialog.detailsText, '校验说明')
  } catch (error) {
    ElMessage.warning(error.message)
    return
  }
  verifyDialog.saving = true
  try {
    const payload = await verifyPamRollbackCheckpoint(
      detail.transaction.id,
      verifyDialog.checkpoint.id,
      { ...verifyDialog.form, details },
    )
    ElMessage.success(
      payload?.verification_state === 'passed'
        ? '检查点校验通过'
        : '检查点校验失败，已标记回滚请求',
    )
    verifyDialog.visible = false
    await refreshDetail()
  } catch (error) {
    ElMessage.error(errorMessage(error, '检查点校验失败'))
  } finally {
    verifyDialog.saving = false
  }
}

async function refreshDetail() {
  if (!detail.transaction?.id) return
  detail.transaction = await getPamChangeTransaction(detail.transaction.id)
  await loadList()
}

function stateLabel(value) {
  return STATE_LABELS[value] || value || '-'
}

function checkpointLabel(value) {
  return CHECKPOINT_LABELS[value] || value || '-'
}

function verifyLabel(value) {
  return VERIFY_LABELS[value] || value || '-'
}

function rollbackLabel(value) {
  return ROLLBACK_LABELS[value] || value || '-'
}

function stateTagType(value) {
  if (value === 'completed') return 'success'
  if (value === 'rolled_back' || value === 'cancelled') return 'danger'
  if (value === 'executing' || value === 'verifying') return 'warning'
  return 'info'
}

function riskTagType(value) {
  if (value === 'L4') return 'danger'
  if (value === 'L3') return 'warning'
  if (value === 'L2') return 'primary'
  return 'info'
}

function healthTagType(value) {
  if (value === 'UP') return 'success'
  if (value === 'DEGRADED') return 'warning'
  if (value === 'DOWN') return 'danger'
  return 'info'
}

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').replace('+00:00', '')
}

function formatJson(value) {
  if (!value || !Object.keys(value).length) return '未填写'
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function errorMessage(error, fallback) {
  return error?.response?.data?.detail
    || error?.response?.data?.message
    || error?.response?.data?.non_field_errors?.[0]
    || fallback
}

onMounted(loadList)
</script>

<style scoped>
.pam-change-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.pam-change-plan {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin: 14px 0;
}
.pam-change-plan-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.pam-change-plan pre {
  margin: 6px 0 0;
  padding: 10px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
.pam-change-checkpoint-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 12px 0 8px;
}
</style>
