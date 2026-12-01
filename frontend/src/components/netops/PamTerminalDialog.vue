<template>
  <el-dialog
    :model-value="modelValue"
    :title="title"
    width="86%"
    top="4vh"
    destroy-on-close
    class="pam-terminal-dialog"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="teardown"
  >
    <div class="pam-terminal-status">
      <span class="pam-status-dot" :class="status"></span>
      <span>{{ statusText }}</span>
      <span class="pam-terminal-hint">会话已录像并审计；空闲 5 分钟或超过 60 分钟自动断开。</span>
    </div>
    <div ref="terminalRef" class="pam-terminal-host"></div>
  </el-dialog>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  token: { type: String, default: '' },
  title: { type: String, default: 'PAM 受控终端' },
})
const emit = defineEmits(['update:modelValue'])

const terminalRef = ref(null)
const status = ref('connecting')
const statusText = ref('连接中...')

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
      cursor: '#6366f1',
      selectionBackground: '#6366f133',
    },
    scrollback: 5000,
  })
  fitAddon = new FitAddon()
  term.loadAddon(fitAddon)
  term.open(terminalRef.value)
  fitAddon.fit()
  term.writeln('\x1b[1;36mPAM 受控终端\x1b[0m')
  term.writeln('\x1b[2m正在建立 SSH 连接...\x1b[0m')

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

function connect() {
  if (!props.token) return
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  ws = new WebSocket(`${protocol}//${window.location.host}/ws/netops/pam/${props.token}/`)
  ws.onopen = () => {
    status.value = 'connected'
    statusText.value = '已连接'
    if (ws && term) {
      ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
    }
  }
  ws.onmessage = (event) => {
    if (!term) return
    try {
      const message = JSON.parse(event.data)
      if (message.type === 'output') {
        term.write(message.data)
      } else if (message.type === 'connected') {
        status.value = 'connected'
        statusText.value = '已连接'
        term.writeln(`\x1b[1;32m✓ ${message.message}\x1b[0m`)
      } else if (message.type === 'notice') {
        term.writeln(`\x1b[1;33m${message.message}\x1b[0m`)
      } else if (message.type === 'error') {
        status.value = 'error'
        statusText.value = '连接异常'
        term.writeln(`\x1b[1;31m✗ ${message.message}\x1b[0m`)
      }
    } catch (error) {
      term.write(event.data)
    }
  }
  ws.onclose = (event) => {
    status.value = 'closed'
    statusText.value = '连接已断开'
    if (!term) return
    const code = Number(event?.code || 0)
    if (code === 4401) {
      term.writeln('\x1b[1;33m会话令牌无效或已过期，请重新发起受控终端。\x1b[0m')
    } else if (code !== 1000) {
      term.writeln('\x1b[1;33m终端连接已断开。\x1b[0m')
    }
  }
  ws.onerror = () => {
    status.value = 'error'
    statusText.value = '连接失败'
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
}

watch(
  () => [props.modelValue, props.token],
  async ([visible, token]) => {
    if (!visible || !token) return
    status.value = 'connecting'
    statusText.value = '连接中...'
    await nextTick()
    teardown()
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
  height: 68vh;
  padding: 10px;
  border-radius: 10px;
  background: #0f172a;
  overflow: hidden;
}
</style>