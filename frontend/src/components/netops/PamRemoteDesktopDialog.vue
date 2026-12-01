<template>
  <el-dialog
    :model-value="modelValue"
    :title="title"
    width="90%"
    top="4vh"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
    @closed="teardown"
  >
    <div class="pam-rdp-status">
      <span class="pam-rdp-dot" :class="status"></span>
      <span>{{ statusText }}</span>
      <span class="pam-rdp-hint">画面由 Guacamole 网关代理，操作记录保存在服务端。</span>
    </div>
    <div ref="displayHost" class="pam-rdp-display" tabindex="0"></div>
  </el-dialog>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  wsUrl: { type: String, default: '' },
  title: { type: String, default: 'PAM 远程桌面' },
})
const emit = defineEmits(['update:modelValue'])

const displayHost = ref(null)
const status = ref('connecting')
const statusText = ref('正在加载远程桌面客户端...')

let client = null
let tunnel = null
let keyboard = null
let mouse = null
let resizeObserver = null
let scriptPromise = null

function loadGuacamole() {
  if (window.Guacamole) return Promise.resolve(window.Guacamole)
  if (scriptPromise) return scriptPromise
  scriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = '/vendor/guacamole/1.6.0/all.min.js'
    script.async = true
    script.onload = () => (window.Guacamole ? resolve(window.Guacamole) : reject(new Error('Guacamole 客户端加载失败')))
    script.onerror = () => reject(new Error('Guacamole 客户端加载失败'))
    document.head.appendChild(script)
  })
  return scriptPromise
}

function absoluteWsUrl(path) {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}${path}`
}

function fitDisplay() {
  if (!client || !displayHost.value) return
  const display = client.getDisplay()
  const element = display.getElement()
  const width = display.getWidth()
  const height = display.getHeight()
  if (!width || !height) return
  const availableWidth = displayHost.value.clientWidth || width
  const availableHeight = displayHost.value.clientHeight || height
  const scale = Math.min(1, availableWidth / width, availableHeight / height)
  element.style.width = `${Math.round(width * scale)}px`
  element.style.height = `${Math.round(height * scale)}px`
  element.style.transform = `scale(${scale})`
  element.style.transformOrigin = 'top left'
}

async function connect() {
  if (!props.wsUrl) return
  let Guacamole
  try {
    Guacamole = await loadGuacamole()
  } catch (error) {
    status.value = 'error'
    statusText.value = error.message
    return
  }
  if (!props.modelValue) return
  tunnel = new Guacamole.WebSocketTunnel(absoluteWsUrl(props.wsUrl))
  client = new Guacamole.Client(tunnel)
  client.onstatechange = (state) => {
    if (state === Guacamole.Client.State.CONNECTED) {
      status.value = 'connected'
      statusText.value = '已连接'
      fitDisplay()
    } else if (state === Guacamole.Client.State.DISCONNECTED) {
      status.value = 'closed'
      statusText.value = '连接已断开'
    }
  }
  client.onerror = (guacError) => {
    status.value = 'error'
    statusText.value = guacError?.message || '远程桌面连接异常'
  }
  const display = client.getDisplay()
  const element = display.getElement()
  displayHost.value.innerHTML = ''
  displayHost.value.appendChild(element)
  display.onresize = () => fitDisplay()
  element.tabIndex = 0
  element.style.outline = 'none'

  keyboard = new Guacamole.Keyboard(displayHost.value)
  keyboard.onkeydown = (keysym) => client && client.sendKeyEvent(1, keysym)
  keyboard.onkeyup = (keysym) => client && client.sendKeyEvent(0, keysym)
  mouse = new Guacamole.Mouse(element)
  const sendMouse = (state) => client && client.sendMouseState(state)
  mouse.onmousedown = sendMouse
  mouse.onmouseup = sendMouse
  mouse.onmousemove = sendMouse

  resizeObserver = new ResizeObserver(() => fitDisplay())
  resizeObserver.observe(displayHost.value)
  displayHost.value.focus()
  client.connect()
}

function teardown() {
  if (resizeObserver) {
    resizeObserver.disconnect()
    resizeObserver = null
  }
  if (keyboard) {
    keyboard.onkeydown = null
    keyboard.onkeyup = null
    keyboard = null
  }
  if (mouse) {
    mouse.onmousedown = null
    mouse.onmouseup = null
    mouse.onmousemove = null
    mouse = null
  }
  if (client) {
    try {
      client.disconnect()
    } catch (error) {
      // 已断开时忽略
    }
    client = null
  }
  tunnel = null
  if (displayHost.value) displayHost.value.innerHTML = ''
}

watch(
  () => [props.modelValue, props.wsUrl],
  async ([visible, url]) => {
    if (!visible || !url) return
    status.value = 'connecting'
    statusText.value = '正在连接远程桌面...'
    await nextTick()
    teardown()
    connect()
  },
)

onBeforeUnmount(teardown)
</script>

<style scoped>
.pam-rdp-status {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-rdp-hint {
  margin-left: auto;
}
.pam-rdp-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--el-color-warning);
}
.pam-rdp-dot.connected {
  background: var(--el-color-success);
}
.pam-rdp-dot.error,
.pam-rdp-dot.closed {
  background: var(--el-color-danger);
}
.pam-rdp-display {
  display: flex;
  align-items: flex-start;
  justify-content: center;
  height: 70vh;
  padding: 8px;
  border-radius: 10px;
  background: #0b1220;
  overflow: auto;
}
</style>