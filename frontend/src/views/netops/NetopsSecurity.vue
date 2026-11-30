<template>
  <div class="fade-in release-page workbench-page-shell">
    <section class="hero panel">
      <div class="release-hero-copy">
        <div class="release-hero-title-row release-hero-title-inline">
          <span class="release-header-icon"><el-icon><Key /></el-icon></span>
          <h2>账号安全</h2>
        </div>
      </div>
    </section>

    <div class="audit-grid">
      <div class="audit-card audit-card--inline" :class="status.enabled ? 'audit-card--success' : 'audit-card--warning'">
        <div class="stat-value">{{ status.enabled ? '已启用' : (status.pending_enrollment ? '待确认' : '未启用') }}</div>
        <div class="stat-label">多因素认证</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ recentActive ? '有效' : '无' }}</div>
        <div class="stat-label">最近验证</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">30s</div>
        <div class="stat-label">动态码周期</div>
      </div>
      <div class="audit-card audit-card--inline">
        <div class="stat-value">{{ mfaValidMinutes }}m</div>
        <div class="stat-label">验后有效期</div>
      </div>
    </div>

    <div class="workbench-card release-content-card">
      <div class="section-toolbar">
        <div class="toolbar-head">
          <span class="toolbar-title">TOTP 多因素认证</span>
          <span class="toolbar-desc">动态码用于高风险操作的二次确认（如 PAM break-glass 授权），每次验证在 {{ mfaValidMinutes }} 分钟内有效。</span>
        </div>
        <div class="workbench-card-actions">
          <el-button :loading="loading" @click="load">
            <el-icon><RefreshRight /></el-icon>
            刷新
          </el-button>
          <el-button v-if="!status.enabled" type="primary" :loading="enrolling" @click="startEnrollment">
            启用 MFA
          </el-button>
          <template v-else>
            <el-button type="primary" @click="openVerify">验证动态码</el-button>
            <el-button type="danger" plain @click="openDisable">关闭 MFA</el-button>
          </template>
        </div>
      </div>

      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="当前 MFA 用于高危操作的二次确认"
        description="登录仍使用平台账号密码；后续接入登录二次验证时会复用同一密钥。密钥只保存在服务端，页面不会再次显示已启用的密钥。"
      />

      <el-descriptions class="netops-security-info" :column="2" border>
        <el-descriptions-item label="账号">{{ status.username || '-' }}</el-descriptions-item>
        <el-descriptions-item label="绑定状态">
          <el-tag size="small" :type="status.enabled ? 'success' : (status.pending_enrollment ? 'warning' : 'info')">
            {{ status.enabled ? '已绑定' : (status.pending_enrollment ? '待确认动态码' : '未绑定') }}
          </el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="最近验证到期">
          {{ status.recent_verified_until ? formatTime(status.recent_verified_until) : '无' }}
        </el-descriptions-item>
        <el-descriptions-item label="验证方式">TOTP（SHA1 / 6 位 / 30 秒）</el-descriptions-item>
      </el-descriptions>
    </div>

    <el-dialog v-model="enroll.visible" title="启用 MFA" width="560px" :close-on-click-modal="false">
      <el-alert
        type="warning"
        :closable="false"
        show-icon
        title="请在身份验证器中添加密钥后再提交动态码"
        description="支持 Microsoft Authenticator、Google Authenticator、1Password 等 TOTP 应用。密钥仅本次展示，请勿截图外传。"
      />
      <el-form label-width="96px" class="netops-security-form">
        <el-form-item label="密钥">
          <el-input :model-value="enroll.secret" readonly>
            <template #append>
              <el-button @click="copyText(enroll.secret)">复制</el-button>
            </template>
          </el-input>
        </el-form-item>
        <el-form-item label="otpauth">
          <el-input :model-value="enroll.otpauth_uri" readonly type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="动态码">
          <el-input v-model="enroll.code" maxlength="6" placeholder="输入身份验证器上的 6 位数字" @keyup.enter="submitEnable" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="enroll.visible = false">取消</el-button>
        <el-button type="primary" :loading="enroll.saving" @click="submitEnable">确认启用</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="verify.visible" title="验证动态码" width="420px" :close-on-click-modal="false">
      <p class="netops-security-hint">验证成功后的 {{ mfaValidMinutes }} 分钟内，可执行 break-glass 等高风险操作。</p>
      <el-input v-model="verify.code" maxlength="6" placeholder="输入 6 位动态码" @keyup.enter="submitVerify" />
      <template #footer>
        <el-button @click="verify.visible = false">取消</el-button>
        <el-button type="primary" :loading="verify.saving" @click="submitVerify">验证</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="disable.visible" title="关闭 MFA" width="420px" :close-on-click-modal="false">
      <el-alert type="error" :closable="false" show-icon title="关闭后高风险操作将无法通过 MFA 复核" />
      <p class="netops-security-hint">请输入当前动态码确认关闭。</p>
      <el-input v-model="disable.code" maxlength="6" placeholder="输入 6 位动态码" @keyup.enter="submitDisable" />
      <template #footer>
        <el-button @click="disable.visible = false">取消</el-button>
        <el-button type="danger" :loading="disable.saving" @click="submitDisable">确认关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Key, RefreshRight } from '@element-plus/icons-vue'
import {
  disableMfa,
  enableMfa,
  enrollMfa,
  getMfaStatus,
  verifyMfa,
} from '@/api/modules/netops'

const loading = ref(false)
const enrolling = ref(false)
const status = reactive({
  username: '',
  enabled: false,
  pending_enrollment: false,
  recent_verified_until: '',
  recent_verification_seconds: 600,
})

const enroll = reactive({ visible: false, saving: false, secret: '', otpauth_uri: '', code: '' })
const verify = reactive({ visible: false, saving: false, code: '' })
const disable = reactive({ visible: false, saving: false, code: '' })

const recentActive = computed(() => {
  if (!status.recent_verified_until) return false
  return new Date(status.recent_verified_until).getTime() > Date.now()
})
const mfaValidMinutes = computed(() => Math.max(1, Math.round((status.recent_verification_seconds || 600) / 60)))

function formatTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString()
}

async function load() {
  loading.value = true
  try {
    const data = await getMfaStatus()
    Object.assign(status, data || {})
    if (!status.recent_verification_seconds) status.recent_verification_seconds = 600
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '加载 MFA 状态失败')
  } finally {
    loading.value = false
  }
}

async function startEnrollment() {
  enrolling.value = true
  try {
    const data = await enrollMfa()
    enroll.secret = data?.secret || ''
    enroll.otpauth_uri = data?.otpauth_uri || ''
    enroll.code = ''
    enroll.visible = true
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '发起 MFA 绑定失败')
  } finally {
    enrolling.value = false
  }
}

async function submitEnable() {
  if (!/^\d{6}$/.test(enroll.code.trim())) {
    ElMessage.warning('请输入 6 位动态码')
    return
  }
  enroll.saving = true
  try {
    await enableMfa({ code: enroll.code.trim() })
    ElMessage.success('MFA 已启用')
    enroll.visible = false
    enroll.secret = ''
    enroll.otpauth_uri = ''
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '启用 MFA 失败')
  } finally {
    enroll.saving = false
  }
}

function openVerify() {
  verify.code = ''
  verify.visible = true
}

async function submitVerify() {
  if (!/^\d{6}$/.test(verify.code.trim())) {
    ElMessage.warning('请输入 6 位动态码')
    return
  }
  verify.saving = true
  try {
    await verifyMfa({ code: verify.code.trim() })
    ElMessage.success('验证成功，高风险操作已解锁')
    verify.visible = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '动态码验证失败')
  } finally {
    verify.saving = false
  }
}

function openDisable() {
  disable.code = ''
  disable.visible = true
}

async function submitDisable() {
  if (!/^\d{6}$/.test(disable.code.trim())) {
    ElMessage.warning('请输入 6 位动态码')
    return
  }
  disable.saving = true
  try {
    await disableMfa({ code: disable.code.trim() })
    ElMessage.success('MFA 已关闭')
    disable.visible = false
    await load()
  } catch (error) {
    ElMessage.error(error?.response?.data?.detail || '关闭 MFA 失败')
  } finally {
    disable.saving = false
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text || '')
    ElMessage.success('已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择文本')
  }
}

onMounted(load)
</script>

<style scoped>
.netops-security-info {
  margin-top: 16px;
}
.netops-security-form {
  margin-top: 16px;
}
.netops-security-hint {
  margin: 12px 0;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
</style>