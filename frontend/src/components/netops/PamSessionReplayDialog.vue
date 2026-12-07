<template>
  <el-dialog
    :model-value="modelValue"
    :title="title || '会话回放'"
    width="86%"
    top="5vh"
    destroy-on-close
    class="pam-replay-dialog"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="teardown"
  >
    <div v-loading="loading" class="pam-replay-body">
      <div class="pam-replay-toolbar">
        <el-tag size="small" effect="plain">{{ formatLabel }}</el-tag>
        <span class="pam-replay-meta">{{ eventCount }} 事件 · 时长 {{ formatOffset(duration) }}</span>
        <el-tag v-if="replay.truncated" size="small" type="warning">已截断</el-tag>
        <div class="pam-replay-spacer" />
        <template v-if="hasPlayer">
          <el-select v-if="isCast" v-model="speed" size="small" style="width: 90px">
            <el-option label="1×" :value="1" />
            <el-option label="2×" :value="2" />
            <el-option label="4×" :value="4" />
          </el-select>
          <el-button size="small" @click="togglePlay">{{ playing ? '暂停' : '播放' }}</el-button>
          <el-button size="small" @click="restart">重播</el-button>
          <el-slider
            v-model="position"
            class="pam-replay-slider"
            :max="duration || 1"
            :step="0.1"
            :show-tooltip="false"
            @change="seek"
          />
          <span class="pam-replay-time">{{ formatOffset(position) }} / {{ formatOffset(duration) }}</span>
        </template>
      </div>

      <div v-if="isCast" ref="terminalRef" class="pam-replay-terminal" />
      <div v-else-if="isGuac && !guacError" ref="displayRef" class="pam-replay-display" />
      <div v-else class="pam-replay-timeline">
        <div
          v-for="(event, index) in visibleEvents"
          :key="index"
          class="pam-replay-event"
          :class="`is-${event.type}`"
        >
          <span class="pam-replay-event-time">+{{ formatOffset(event.time) }}</span>
          <el-tag size="small" effect="plain">{{ eventLabel(event.type) }}</el-tag>
          <span class="pam-replay-event-data">{{ event.data || '（同步点）' }}</span>
        </div>
        <el-empty v-if="!visibleEvents.length" description="录像中没有可回放的指令" :image-size="70" />
      </div>

      <el-alert
        v-if="guacError"
        class="pam-replay-alert"
        type="warning"
        :closable="false"
        show-icon
        :title="guacError"
      />
      <div class="pam-replay-note">
        终端录像回放使用服务端解析的脱敏时间线；远程桌面录像经会话权限与审计加载，在浏览器本地渲染画面，不连接目标主机。
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import { getPamSessionRecordingStream, getPamSessionReplay } from '@/api/modules/netops'
import { loadGuacamole } from '@/utils/guacamole'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  sessionId: { type: String, default: '' },
  title: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const terminalRef = ref(null)
const displayRef = ref(null)
const guacError = ref('')
const loading = ref(false)
const replay = ref({})
const events = ref([])
const duration = ref(0)
const eventCount = ref(0)
const position = ref(0)
const speed = ref(1)
const playing = ref(false)

let term = null
let fitAddon = null
let timer = null
let index = 0
let clock = 0
let recording = null
let positionTimer = null

const isCast = computed(() => replay.value.format === 'asciicast')
const isGuac = computed(() => replay.value.format === 'guacamole')
const hasPlayer = computed(() => (isCast.value || isGuac.value) && !guacError.value)
const formatLabel = computed(() => {
  if (replay.value.format === 'asciicast') return 'asciicast'
  if (replay.value.format === 'guacamole') return 'guacamole'
  return replay.value.format || '未知格式'
})
const visibleEvents = computed(() => events.value.slice(0, 800))

function formatOffset(value) {
  const total = Math.max(0, Math.round(Number(value || 0)))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const base = `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
  return hours ? `${hours}:${base}` : base
}

function eventLabel(type) {
  const labels = {
    output: '输出',
    input: '输入',
    resize: '尺寸',
    marker: '标记',
    sync: '同步',
    image: '图像',
  }
  return labels[type] || type || '-'
}

function clearTimer() {
  if (timer) {
    clearTimeout(timer)
    timer = null
  }
}

function writeEvent(event) {
  if (!term || !event) return
  if (event.type === 'output' && event.data) {
    term.write(event.data)
  } else if (event.type === 'marker' && event.data) {
    term.writeln(`\r\n\x1b[2m[${formatOffset(event.time)}] ${event.data}\x1b[0m`)
  }
}

function pause() {
  playing.value = false
  clearTimer()
  if (recording?.isPlaying()) recording.pause()
}

function schedule() {
  clearTimer()
  const next = events.value[index]
  if (!next) {
    playing.value = false
    position.value = duration.value
    return
  }
  const delay = Math.max(0, ((next.time - clock) * 1000) / Math.max(1, speed.value))
  timer = setTimeout(() => {
    clock = next.time
    writeEvent(next)
    index += 1
    position.value = clock
    schedule()
  }, delay)
}

function playFrom(start) {
  clearTimer()
  if (!isCast.value) return
  const target = Math.max(0, Math.min(Number(start || 0), duration.value))
  index = 0
  clock = 0
  if (term) term.reset()
  while (index < events.value.length && events.value[index].time <= target) {
    writeEvent(events.value[index])
    clock = events.value[index].time
    index += 1
  }
  position.value = clock
  playing.value = true
  schedule()
}

function togglePlay() {
  if (isGuac.value) {
    if (!recording) return
    if (recording.isPlaying()) recording.pause()
    else recording.play()
    return
  }
  if (!isCast.value) return
  if (playing.value) {
    pause()
    return
  }
  if (position.value >= duration.value - 0.05) {
    playFrom(0)
  } else {
    playFrom(position.value)
  }
}

function seek(value) {
  if (isGuac.value) {
    if (recording) recording.seek((Number(value) || 0) * 1000)
    return
  }
  if (!isCast.value) return
  const wasPlaying = playing.value
  playFrom(value)
  if (!wasPlaying) pause()
}

function restart() {
  if (isGuac.value) {
    if (recording) recording.seek(0)
    position.value = 0
    return
  }
  playFrom(0)
}

function clearPositionTimer() {
  if (positionTimer) {
    clearInterval(positionTimer)
    positionTimer = null
  }
}

function followPosition() {
  clearPositionTimer()
  // SessionRecording 播放时不回调进度，只能定时读取当前位置。
  positionTimer = setInterval(() => {
    if (recording) position.value = recording.getPosition() / 1000
  }, 250)
}

async function initGuacPlayer() {
  const Guacamole = await loadGuacamole()
  const blob = await getPamSessionRecordingStream(props.sessionId)
  if (!props.modelValue) return
  const playback = new Guacamole.SessionRecording(blob)
  recording = playback
  playback.onload = () => {
    duration.value = Math.max(duration.value, playback.getDuration() / 1000)
    position.value = Math.min(position.value, duration.value)
  }
  playback.onprogress = (total) => {
    // Guacamole 记录的 sync 时间戳是毫秒，页面统一用秒。
    if (total / 1000 > duration.value) duration.value = total / 1000
  }
  playback.onseek = (value) => {
    position.value = value / 1000
  }
  playback.onplay = () => {
    playing.value = true
    followPosition()
  }
  playback.onpause = () => {
    position.value = playback.getPosition() / 1000
    playing.value = false
    clearPositionTimer()
  }
  playback.onerror = (message) => {
    guacError.value = message || '录像画面加载失败'
  }
  if (displayRef.value) {
    displayRef.value.appendChild(playback.getDisplay().getElement())
  }
}

function initTerminal() {
  if (!terminalRef.value) return
  term = new Terminal({
    cursorBlink: false,
    disableStdin: true,
    fontSize: 13,
    fontFamily: "'Cascadia Code', 'Fira Code', 'Consolas', 'Monaco', monospace",
    theme: {
      background: '#0f172a',
      foreground: '#e2e8f0',
      cursor: '#6366f1',
    },
    scrollback: 5000,
  })
  fitAddon = new FitAddon()
  term.loadAddon(fitAddon)
  term.open(terminalRef.value)
  fitAddon.fit()
}

function teardown() {
  pause()
  clearPositionTimer()
  if (recording) {
    recording.abort?.()
    recording.disconnect?.()
    recording = null
  }
  if (term) {
    term.dispose()
    term = null
  }
  fitAddon = null
  replay.value = {}
  events.value = []
  duration.value = 0
  eventCount.value = 0
  position.value = 0
  index = 0
  clock = 0
  guacError.value = ''
}

async function load() {
  if (!props.sessionId) return
  loading.value = true
  teardown()
  try {
    const payload = await getPamSessionReplay(props.sessionId)
    replay.value = payload || {}
    events.value = Array.isArray(payload?.events) ? payload.events : []
    duration.value = Number(payload?.duration || 0)
    eventCount.value = Number(payload?.event_count || events.value.length)
    await nextTick()
    if (isCast.value) {
      initTerminal()
      if (term) {
        term.writeln('\x1b[2m点击「播放」开始回放。\x1b[0m')
      }
    } else if (isGuac.value) {
      await initGuacPlayer()
    }
  } catch (error) {
    const message = error?.response?.data?.detail || '加载回放数据失败'
    if (isGuac.value) guacError.value = message
    ElMessage.error(message)
  } finally {
    loading.value = false
  }
}

watch(
  () => props.modelValue,
  (visible) => {
    if (visible) load()
    else pause()
  },
)

onBeforeUnmount(teardown)
</script>

<style scoped>
.pam-replay-body {
  min-height: 320px;
}
.pam-replay-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
}
.pam-replay-meta {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.pam-replay-spacer {
  flex: 1;
}
.pam-replay-slider {
  width: 220px;
}
.pam-replay-time {
  font-family: var(--el-font-family-mono, monospace);
  font-size: 12px;
  color: var(--el-text-color-secondary);
  min-width: 88px;
  text-align: right;
}
.pam-replay-terminal {
  height: 62vh;
  background: #0f172a;
  border-radius: 8px;
  padding: 10px;
}
.pam-replay-display {
  height: 62vh;
  overflow: auto;
  background: #000;
  border-radius: 8px;
  padding: 10px;
}
.pam-replay-alert {
  margin-top: 10px;
}
.pam-replay-timeline {
  max-height: 62vh;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  padding: 8px 12px;
}
.pam-replay-event {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 4px 0;
  border-bottom: 1px dashed var(--el-border-color-lighter);
  font-size: 12px;
}
.pam-replay-event:last-child {
  border-bottom: none;
}
.pam-replay-event-time {
  font-family: var(--el-font-family-mono, monospace);
  color: var(--el-text-color-secondary);
  min-width: 64px;
}
.pam-replay-event-data {
  white-space: pre-wrap;
  word-break: break-all;
  color: var(--el-text-color-primary);
}
.pam-replay-note {
  margin-top: 10px;
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
</style>
