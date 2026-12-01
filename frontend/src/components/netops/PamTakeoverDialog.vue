<template>
  <el-dialog
    :model-value="modelValue"
    :title="title || '实时接管'"
    width="86%"
    top="4vh"
    destroy-on-close
    class="pam-terminal-dialog"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="teardown"
  >
    <div class="pam-terminal-status">
      <span class="pam-status-dot" :class="statusClass"></span>
      <span>{{ statusText }}</span>
      <span class="pam-terminal-hint">接管期间会话用户输入被锁定；接管与解除均写入会话干预审计。</span>
    </div>
    <div ref="terminalRef" class="pam-terminal-host" />
  </el-dialog>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import { takeoverPamSession } from '@/api/modules/netops'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  sessionId: { type: String, default: '' },
  title: { type: String, default: 'PAM 实时接管' },
})
const emit = defineEmits(['update:modelValue'])

const terminalRef = ref(null)
const statusClass = ref('connecting')
const statusText = ref('正在申请接管...')

let term = null
let fitAddon = null
let ws = null
let resizeObserver = null

function initTerminal() {
  if (!terminalRef.value) return
  term = new Terminal({
    cursorBlink: true,
    fontSize: 14,
    fontFamily: "'Cascadia Code', 'Fira Code', 'Consolas', 'Monaco', monospace",
    theme: {
      background: '#0f172a',
      foreground: '#e2e8f0',
      cursor: '#f59e0b',
      selectionBackground: '#f59e0b33',
    },
    scrollback: 5000,
  })
  fitAddon = new FitAddon()
  term.loadAddon(fitAddon)
  term.open(terminalRef.value)
  fitAddon.fit()
  term.writeln('\x1b[1;33mPAM 实时接管\x1b[0m')
  term.writeln('\x1b[2m正在建立接管通道...\x1b[0m')

  term.onData((data) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'input', data }))
    }
  })

  resizeObserver = new ResizeObserver(() => {
    if (!fitAddon || !term) return
    fitAddon.fit()
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
    }
  })
  resizeObserver.observe(terminalRef.value)
}

async function connect() {
  if (!props.sessionId) return
  statusClass.value = 'connecting'
  statusText.value = '正在申请接管...'
  try {
    const payload = await takeoverPamSession(props.sessionId)
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${protocol}//${window.location.host}${payload.ws_url}`
    ws = new WebSocket(url)
    ws.onopen = () => {
      statusClass.value = 'connected'
      statusText.value = `接管通道已建立 · 会话用户 ${payload.requester_username || '-'}`
      if (term) {
        term.writeln('\x1b[1;32m接管通道已建立，输入将直接发送到目标会话。\x1b[0m')
        ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
      }
    }
    ws.onmessage = (event) => {
      let message = null
      try {
        message = JSON.parse(event.data)
      } catch {
        return
      }
      if (!message) return
      if (message.type === 'output') {
        term?.write(message.data || '')
      } else if (message.type === 'takeover_ready') {
        statusClass.value = 'connected'
        statusText.value = `接管通道已建立 · 会话用户 ${message.requester || '-'}`
      } else if (message.type === 'notice') {
        const text = `[${message.actor || '系统'}] ${message.message || message.action || ''}`
        term?.writeln(`\r\n\x1b[1;33m${text}\x1b[0m`)
        if (message.action === 'terminate') {
          statusClass.value = 'closed'
          statusText.value = '会话已被终止'
        }
      }
    }
    ws.onclose = (event) => {
      statusClass.value = 'closed'
      statusText.value = event.code === 4403 ? '没有接管权限' : '接管通道已关闭'
    }
    ws.onerror = () => {
      statusClass.value = 'error'
      statusText.value = '接管通道异常'
    }
  } catch (error) {
    statusClass.value = 'error'
    statusText.value = '申请接管失败'
    ElMessage.error(error?.response?.data?.detail || '申请接管失败')
  }
}

function teardown() {
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
  if (ws) {
    ws.onopen = null
    ws.onmessage = null
    ws.onclose = null
    ws.onerror = null
    ws.close()
    ws = null
  }
  if (term) {
    term.dispose()
    term = null
  }
  fitAddon = null
  statusClass.value = 'connecting'
  statusText.value = '正在申请接管...'
}

watch(
  () => [props.modelValue, props.sessionId],
  async ([visible]) => {
    if (!visible) {
      teardown()
      return
    }
    await nextTick()
    initTerminal()
    connect()
  },
)

onBeforeUnmount(teardown)
</script>

<style scoped>
.pam-terminal-status {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-terminal-hint {
  margin-left: auto;
}
.pam-status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--el-color-warning);
}
.pam-status-dot.connected {
  background: var(--el-color-success);
}
.pam-status-dot.error,
.pam-status-dot.closed {
  background: var(--el-color-danger);
}
.pam-terminal-host {
  height: 62vh;
  padding: 10px;
  border-radius: 10px;
  background: #0f172a;
  overflow: hidden;
}
</style>
