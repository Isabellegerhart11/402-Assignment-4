<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import MarketChart from './components/MarketChart.vue'
import { LiveVoiceConversation } from './voiceConversation.js'

const backendStatus = ref('checking')
const historyStatus = ref('loading')
const candles = ref([])
const errorMessage = ref('')
const mode = ref('live')
const symbol = ref('AAPL')
const timeframe = ref('1m')
const source = ref('Yahoo Finance live')
const feedStatus = ref('idle')
const streamStatus = ref('disconnected')
const lastSourceTime = ref(null)
const latestComplete = ref(null)
const coverage = ref(null)
const ageTick = ref(0)
const replayOptions = ref([])
const replayStart = ref('')
const replayEnd = ref('')
const replaySpeed = ref('100')
const replayStatus = ref('idle')
const replayPosition = ref(0)
const replayTotal = ref(0)
const replayObservationTime = ref(null)
const replayReceiptTime = ref(null)
const replayMessage = ref('')
const backtestOptions = ref([])
const backtestSymbol = ref('AAPL')
const backtestTimeframe = ref('1m')
const backtestStart = ref('')
const backtestEnd = ref('')
const backtestShortWindow = ref('5')
const backtestLongWindow = ref('20')
const backtestStartingCash = ref('1000')
const backtestOrderSize = ref('1')
const backtestResult = ref(null)
const backtestBusy = ref(false)
const backtestError = ref('')
const backtestMessage = ref('')
const movingAverages = ref({ short_window: 5, long_window: 20, points: [] })
const shortWindowInput = ref('5')
const longWindowInput = ref('20')
const appliedShortWindow = ref(5)
const appliedLongWindow = ref(20)
const indicatorTypes = ref([])
const configuredIndicators = ref([])
const indicatorTypeInput = ref('rolling_range')
const indicatorNameInput = ref('')
const indicatorWindowInput = ref('2')
const indicatorFormError = ref('')
const indicatorFormMessage = ref('')
const savingIndicator = ref(false)
const removingIndicatorId = ref(null)
const paperAccount = ref({
  cash_balance: 0,
  shares_held: 0,
  orders: [],
  pnl_history: [],
  current_pnl: null,
  fill_rule: '',
})
const paperQuantity = ref('1')
const paperFeedback = ref('')
const paperError = ref('')
const paperSubmitting = ref(false)
const lastPaperRequest = ref(null)
const decisionSnapshot = ref(null)
const modelDecision = ref(null)
const decisionError = ref('')
const decisionMessage = ref('')
const snapshotSubmitting = ref(false)
const decisionSubmitting = ref(false)
const chartAnalysisSubmitting = ref(false)
const marketChart = ref(null)
const chartCapture = ref(null)
const automationSession = ref(null)
const automationExecutions = ref([])
const automationBusy = ref(false)
const automationError = ref('')
const automationMessage = ref('')
const voiceDecisionId = ref('')
const voiceSummary = ref(null)
const voiceLoading = ref(false)
const voiceStarting = ref(false)
const voiceStatus = ref('Choose a saved decision to discuss.')
const voiceError = ref('')
const voiceMicrophoneActive = ref(false)
const voiceSessionId = ref(null)
const voiceTranscript = ref([])
const voiceAudio = ref(null)
const chatQuestion = ref('')
const chatTranscript = ref([])
const chatBusy = ref(false)
const chatError = ref('')
const chatGrounding = ref(null)
const currentPage = ref('chart')
const timeframeOptions = [
  { value: '1m', label: '1 minute' },
  { value: '5m', label: '5 minutes' },
  { value: '15m', label: '15 minutes' },
  { value: '1h', label: '1 hour' },
  { value: '1d', label: 'Daily' },
]

let marketSocket
let socketGeneration = 0
let ageTimer
let automationGeneration = 0
let automationQueue = Promise.resolve()
let automatedCandleTimestamps = new Set()
let voiceConversation = null

function pageFromHash() {
  if (globalThis.location?.hash === '#watchlist-agents') return 'agents'
  if (globalThis.location?.hash === '#sma-backtest') return 'backtest'
  return 'chart'
}

function syncPageFromHash() {
  currentPage.value = pageFromHash()
}

const timeframeLabel = computed(
  () => timeframeOptions.find((option) => option.value === timeframe.value)?.label ?? timeframe.value,
)

const smaWindowError = computed(() => {
  const shortWindow = Number(shortWindowInput.value)
  const longWindow = Number(longWindowInput.value)
  if (!Number.isInteger(shortWindow) || !Number.isInteger(longWindow)) {
    return 'Both SMA windows must be whole numbers.'
  }
  if (shortWindow <= 0 || longWindow <= 0) {
    return 'Both SMA windows must be positive.'
  }
  if (shortWindow >= longWindow) {
    return 'The short SMA window must be smaller than the long window.'
  }
  return ''
})

const backtestValidationError = computed(() => {
  const shortWindow = Number(backtestShortWindow.value)
  const longWindow = Number(backtestLongWindow.value)
  const startingCash = Number(backtestStartingCash.value)
  const orderSize = Number(backtestOrderSize.value)
  if (!backtestSymbol.value || !backtestStart.value || !backtestEnd.value) {
    return 'Choose a recorded symbol and date range.'
  }
  if (!Number.isInteger(shortWindow) || !Number.isInteger(longWindow)) {
    return 'Both SMA windows must be whole numbers.'
  }
  if (shortWindow <= 0 || longWindow <= 0 || shortWindow >= longWindow) {
    return 'Use positive SMA windows with the short window smaller than the long window.'
  }
  if (!Number.isFinite(startingCash) || startingCash <= 0) {
    return 'Starting cash must be greater than zero.'
  }
  if (!Number.isInteger(orderSize) || orderSize <= 0) {
    return 'Order size must be a positive whole number.'
  }
  const start = Date.parse(backtestStart.value)
  const end = Date.parse(backtestEnd.value)
  if (!Number.isFinite(start) || !Number.isFinite(end) || start > end) {
    return 'Use a valid UTC range whose start does not follow its end.'
  }
  return ''
})

const sourceAge = computed(() => {
  ageTick.value
  if (!lastSourceTime.value) return 'No observation yet'
  const seconds = Math.max(
    0,
    Math.floor((Date.now() - new Date(lastSourceTime.value).getTime()) / 1000),
  )
  if (seconds < 60) return `${seconds}s old`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m old`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h old`
  return `${Math.floor(seconds / 86400)}d old`
})

const observationDisplay = computed(() => {
  if (mode.value === 'replay') {
    return replayObservationTime.value ?? 'Replay not started'
  }
  return sourceAge.value
})

const formingTimestamp = computed(() =>
  latestComplete.value === false ? candles.value.at(-1)?.timestamp ?? null : null,
)

const paperFillCount = computed(
  () => paperAccount.value.orders.filter((order) => order.fill).length,
)

const automationActive = computed(() => Boolean(automationSession.value?.active))
const voiceBadgeText = computed(() => {
  if (voiceMicrophoneActive.value) return 'Microphone active'
  if (voiceSummary.value) return 'Ready · microphone off'
  return 'Decision required'
})

const scannerWatchlistRows = computed(() => {
  const completed = candles.value.filter(
    (candle) => candle.complete !== false && candle.timestamp !== formingTimestamp.value,
  )
  const close1 = completed.at(-2)?.close ?? null
  const close2 = completed.at(-1)?.close ?? null
  const change = close1 == null || close2 == null ? null : Number(close2) - Number(close1)
  const tickers = [...new Set([symbol.value, 'AAPL', 'MSFT', 'NVDA', 'AMD', 'SPY'])].slice(0, 5)
  return tickers.map((ticker) => {
    if (ticker === symbol.value) {
      return {
        ticker,
        source: mode.value === 'replay' ? 'Recorded' : 'Yahoo Finance',
        close1,
        close2,
        change,
        scanner: modelDecision.value ? 'Selected' : close2 == null ? 'Waiting' : 'Ready',
      }
    }
    return {
      ticker,
      source: 'Not loaded',
      close1: null,
      close2: null,
      change: null,
      scanner: 'Missing',
    }
  })
})

const assessmentAction = computed(
  () =>
    modelDecision.value?.agent_review?.analyst?.action ??
    modelDecision.value?.model_proposal?.action ??
    'wait',
)

const assessmentConfidence = computed(
  () => modelDecision.value?.agent_review?.analyst?.confidence ?? null,
)

const assessmentTimestamp = computed(
  () =>
    decisionSnapshot.value?.market_data?.candle?.timestamp ??
    candles.value.at(-1)?.timestamp ??
    null,
)

const agentActivityEntries = computed(() => {
  const entries = []
  for (const execution of automationExecutions.value) {
    entries.push({
      id: `automation-${execution.id}`,
      role: 'Automation',
      message: `${execution.symbol} ${execution.outcome}: ${execution.reason}`,
      reference: execution.decision_id ?? '',
    })
  }
  if (modelDecision.value) {
    entries.push({
      id: `decision-${modelDecision.value.id}`,
      role: 'Decision',
      message: `${symbol.value} ${assessmentAction.value.toUpperCase()} · ${modelDecision.value.validation_status.replaceAll('_', ' ')}`,
      reference: modelDecision.value.id,
    })
    if (modelDecision.value.agent_review) {
      entries.push({
        id: `review-${modelDecision.value.id}`,
        role: 'Reviewer',
        message: modelDecision.value.agent_review.reviewer.detail,
        reference: modelDecision.value.id,
      })
      entries.push({
        id: `python-${modelDecision.value.id}`,
        role: 'Python',
        message: modelDecision.value.agent_review.final_check.detail,
        reference: modelDecision.value.id,
      })
    }
  }
  if (chartCapture.value) {
    entries.push({
      id: `capture-${chartCapture.value.context.cutoff}`,
      role: 'Evidence',
      message: `${chartCapture.value.context.symbol} chart frozen through ${chartCapture.value.context.cutoff}.`,
      reference: chartCapture.value.context.candle_count
        ? `${chartCapture.value.context.candle_count} candles`
        : '',
    })
  }
  for (const order of [...paperAccount.value.orders].reverse().slice(0, 6)) {
    entries.push({
      id: `order-${order.id}`,
      role: 'Paper account',
      message: `Order #${order.id} ${order.requested_action} ${order.status}.`,
      reference: order.fill ? `Filled ${formatMoney(order.fill.price)}` : '',
    })
  }
  if (!entries.length) {
    entries.push({
      id: 'monitor-ready',
      role: 'Monitor',
      message: 'Waiting for a completed-candle chart review.',
      reference: '',
    })
  }
  return entries.slice(0, 18)
})

function formatMoney(value) {
  return new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    minimumFractionDigits: 2,
  }).format(Number(value ?? 0))
}

function formatOrderTime(value) {
  return value ? new Date(value).toLocaleString() : '—'
}

function formatPnl(value) {
  return value === null || value === undefined ? 'Unavailable' : formatMoney(value)
}

function formatPercent(value) {
  return value === null || value === undefined ? 'Unavailable' : `${Number(value).toFixed(2)}%`
}

function formatScannerPrice(value) {
  return value === null || value === undefined ? '—' : Number(value).toFixed(2)
}

function formatScannerChange(value) {
  if (value === null || value === undefined) return '—'
  const numeric = Number(value)
  return `${numeric > 0 ? '+' : ''}${numeric.toFixed(2)}`
}

function paperRequestId() {
  return globalThis.crypto?.randomUUID?.() ?? `paper-${Date.now()}-${Math.random()}`
}

function addVoiceTranscript(entry) {
  const next = [...voiceTranscript.value]
  const last = next.at(-1)
  if (last?.role === entry.role && !last.final) {
    last.text = entry.final ? entry.text : `${last.text}${entry.text}`
    last.final = entry.final
  } else {
    next.push({ role: entry.role, text: entry.text, final: entry.final })
  }
  voiceTranscript.value = next
}

async function selectVoiceDecision(decisionId) {
  if (!decisionId) return
  voiceConversation?.cleanup('Voice conversation ended. Microphone released.')
  voiceConversation = null
  voiceLoading.value = true
  voiceError.value = ''
  voiceStatus.value = 'Loading the selected read-only decision…'
  voiceTranscript.value = []
  voiceSessionId.value = null
  try {
    const response = await fetch(`/api/voice/decisions/${encodeURIComponent(decisionId)}`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    voiceDecisionId.value = body.decision_id
    voiceSummary.value = body
    voiceStatus.value = 'Ready. Start voice when you want to discuss this decision.'
  } catch (error) {
    voiceSummary.value = null
    voiceDecisionId.value = ''
    voiceError.value = error.message
    voiceStatus.value = 'The decision could not be prepared for voice.'
  } finally {
    voiceLoading.value = false
  }
}

async function startVoiceConversation() {
  if (!voiceDecisionId.value || !voiceSummary.value || voiceStarting.value) return
  voiceStarting.value = true
  voiceError.value = ''
  voiceTranscript.value = []
  voiceSessionId.value = null
  try {
    const configurationResponse = await fetch('/api/voice/configuration')
    const configuration = await configurationResponse.json()
    if (!configurationResponse.ok) {
      throw new Error(configuration.detail ?? `HTTP ${configurationResponse.status}`)
    }
    if (!configuration.configured) {
      throw new Error('The backend needs OPENAI_API_KEY before a live voice session can start.')
    }
    if (!navigator.mediaDevices?.getUserMedia || !globalThis.RTCPeerConnection) {
      throw new Error('This browser does not provide the required microphone and WebRTC features.')
    }

    voiceConversation?.cleanup()
    voiceConversation = new LiveVoiceConversation({
      decisionId: voiceDecisionId.value,
      audioElement: voiceAudio.value,
      onStatus: (status) => {
        voiceStatus.value = status
      },
      onMicrophone: (active) => {
        voiceMicrophoneActive.value = active
      },
      onTranscript: addVoiceTranscript,
      onSession: (sessionId) => {
        voiceSessionId.value = sessionId
      },
    })
    await voiceConversation.start()
  } catch (error) {
    voiceError.value = error.message
    if (!voiceStatus.value.startsWith('Voice startup failed')) {
      voiceStatus.value = `Voice startup failed: ${error.message}`
    }
  } finally {
    voiceStarting.value = false
  }
}

function endVoiceConversation() {
  voiceConversation?.end()
}

function clearTypedChat() {
  chatQuestion.value = ''
  chatTranscript.value = []
  chatError.value = ''
  chatGrounding.value = null
}

function askTypedChatExample(question) {
  chatQuestion.value = question
  return sendTypedChatQuestion()
}

async function sendTypedChatQuestion() {
  const question = chatQuestion.value.trim()
  if (!question || chatBusy.value) return
  const history = chatTranscript.value
    .slice(-8)
    .map((entry) => ({ role: entry.role, text: entry.text }))
  chatTranscript.value = [...chatTranscript.value, { role: 'user', text: question }]
  chatQuestion.value = ''
  chatBusy.value = true
  chatError.value = ''
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        history,
        symbol: symbol.value,
        timeframe: timeframe.value,
        short_window: appliedShortWindow.value,
        long_window: appliedLongWindow.value,
        decision_id: voiceDecisionId.value || null,
        as_of: mode.value === 'replay' ? replayObservationTime.value : null,
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    chatTranscript.value = [
      ...chatTranscript.value,
      {
        role: 'assistant',
        text: body.answer,
        provider: `${body.provider} · ${body.model}`,
      },
    ]
    chatGrounding.value = body.grounding
  } catch (error) {
    chatError.value = error.message
  } finally {
    chatBusy.value = false
  }
}

async function checkBackend() {
  backendStatus.value = 'checking'
  try {
    const response = await fetch('/api/health')
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }
    backendStatus.value = 'connected'
  } catch {
    backendStatus.value = 'unavailable'
  }
}

async function loadHistory() {
  historyStatus.value = 'loading'
  errorMessage.value = ''

  try {
    const query = new URLSearchParams({
      symbol: symbol.value,
      timeframe: timeframe.value,
      short_window: String(appliedShortWindow.value),
      long_window: String(appliedLongWindow.value),
    })
    const response = await fetch(`/api/history?${query}`)
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    const body = await response.json()
    const items = body.items ?? []
    const rows = items.map((item) => ({
      ...item.candle,
      volume_status: item.volume_status,
    }))
    if (!Array.isArray(rows)) throw new Error('Invalid candle history response')

    candles.value = rows
    source.value = body.source ?? source.value
    feedStatus.value = body.feed_status ?? feedStatus.value
    latestComplete.value = items.at(-1)?.complete ?? null
    coverage.value = items.at(-1)?.coverage ?? null
    movingAverages.value = body.moving_averages ?? {
      short_window: appliedShortWindow.value,
      long_window: appliedLongWindow.value,
      points: [],
    }
    configuredIndicators.value = body.configured_indicators ?? []
    historyStatus.value = 'ready'
  } catch (error) {
    candles.value = []
    movingAverages.value = {
      short_window: appliedShortWindow.value,
      long_window: appliedLongWindow.value,
      points: [],
    }
    historyStatus.value = 'unavailable'
    errorMessage.value = error.message
  }
}

async function loadIndicatorTypes() {
  try {
    const response = await fetch('/api/indicators/types')
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const body = await response.json()
    indicatorTypes.value = body.types ?? []
    if (!indicatorTypes.value.some((item) => item.type === indicatorTypeInput.value)) {
      indicatorTypeInput.value = indicatorTypes.value[0]?.type ?? ''
    }
  } catch (error) {
    indicatorFormError.value = `Indicator types unavailable: ${error.message}`
  }
}

async function loadIndicatorConfigurations() {
  try {
    const query = new URLSearchParams({ symbol: symbol.value, timeframe: timeframe.value })
    const response = await fetch(`/api/indicators?${query}`)
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const body = await response.json()
    configuredIndicators.value = (body.items ?? []).map((item) => ({ ...item, points: [] }))
  } catch (error) {
    indicatorFormError.value = `Saved indicators unavailable: ${error.message}`
  }
}

async function loadPaperAccount() {
  try {
    const query = new URLSearchParams({ symbol: symbol.value })
    const response = await fetch(`/api/paper/account?${query}`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    paperAccount.value = body
  } catch (error) {
    paperError.value = `Paper account unavailable: ${error.message}`
  }
}

function seedAutomatedCandleTimestamps() {
  automatedCandleTimestamps = new Set(
    candles.value
      .filter((candle) => candle.timestamp !== formingTimestamp.value)
      .map((candle) => candle.timestamp),
  )
}

function upsertAutomationExecution(execution) {
  const next = automationExecutions.value.filter((item) => item.id !== execution.id)
  automationExecutions.value = [execution, ...next].sort((left, right) => right.id - left.id)
}

async function loadPaperAutomation() {
  try {
    const query = new URLSearchParams({
      symbol: symbol.value,
      timeframe: timeframe.value,
      strategy: 'sma-crossover-v1',
    })
    const response = await fetch(`/api/paper/automation?${query}`)
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    const previousId = automationSession.value?.id
    automationSession.value = body.session
    automationExecutions.value = body.executions ?? []
    if (body.session?.id && body.session.id !== previousId) {
      automationGeneration += 1
    }
  } catch (error) {
    automationError.value = `Automation records unavailable: ${error.message}`
  }
}

async function startPaperAutomation() {
  automationError.value = ''
  automationMessage.value = ''
  try {
    const response = await fetch('/api/paper/automation/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: symbol.value,
        timeframe: timeframe.value,
        strategy: 'sma-crossover-v1',
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    automationGeneration += 1
    automationSession.value = body
    seedAutomatedCandleTimestamps()
    automationMessage.value =
      'Paper automation is on. The next newly completed candle will be captured and reviewed.'
  } catch (error) {
    automationError.value = error.message
  }
}

async function stopPaperAutomation() {
  const session = automationSession.value
  if (!session) return
  automationGeneration += 1
  automationSession.value = { ...session, active: false }
  automationMessage.value = 'Stopping paper automation…'
  automationError.value = ''
  try {
    const response = await fetch('/api/paper/automation/stop', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session_id: session.id }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    automationSession.value = body
    automationMessage.value =
      'Paper automation is off. Late model replies and unfilled automated orders cannot execute.'
    await Promise.all([loadPaperAccount(), loadPaperAutomation()])
  } catch (error) {
    automationError.value = error.message
  }
}

async function recordAutomationFailure(sessionId, candleTimestamp, reason) {
  const response = await fetch('/api/paper/automation/skips', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId,
      candle_timestamp: candleTimestamp,
      reason,
    }),
  })
  const body = await response.json()
  if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
  upsertAutomationExecution(body)
  return body
}

async function runPaperAutomation(candleTimestamp, session, generation) {
  if (
    generation !== automationGeneration ||
    automationSession.value?.id !== session.id ||
    !automationSession.value?.active
  ) {
    return
  }
  if (!marketChart.value) {
    await recordAutomationFailure(
      session.id,
      candleTimestamp,
      'The chart was unavailable, so analysis and execution were skipped.',
    )
    return
  }
  automationBusy.value = true
  automationError.value = ''
  automationMessage.value = `Capturing completed candle ${candleTimestamp}…`
  try {
    await nextTick()
    const capture = await marketChart.value.captureChartAt(candleTimestamp)
    chartCapture.value = capture

    const snapshotResponse = await fetch('/api/decision-snapshots', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: capture.context.symbol,
        timeframe: capture.context.timeframe,
        candle_timestamp: capture.context.cutoff,
        short_window: appliedShortWindow.value,
        long_window: appliedLongWindow.value,
      }),
    })
    const snapshotBody = await snapshotResponse.json()
    if (!snapshotResponse.ok) {
      throw new Error(snapshotBody.detail ?? `HTTP ${snapshotResponse.status}`)
    }
    decisionSnapshot.value = snapshotBody
    if (snapshotBody.eligibility.status !== 'eligible') {
      await recordAutomationFailure(
        session.id,
        candleTimestamp,
        `Snapshot was ineligible: ${snapshotBody.eligibility.reason}`,
      )
      automationMessage.value = 'The completed candle was recorded as skipped.'
      return
    }

    const decisionResponse = await fetch('/api/decisions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        snapshot_id: snapshotBody.id,
        chart_image: capture.image_data_url,
        chart_context: { ...capture.context, snapshot_id: snapshotBody.id },
      }),
    })
    const decisionBody = await decisionResponse.json()
    if (!decisionResponse.ok) {
      throw new Error(decisionBody.detail ?? `HTTP ${decisionResponse.status}`)
    }
    modelDecision.value = decisionBody

    const applyResponse = await fetch('/api/paper/automation/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: session.id,
        decision_id: decisionBody.id,
      }),
    })
    const applyBody = await applyResponse.json()
    if (!applyResponse.ok) throw new Error(applyBody.detail ?? `HTTP ${applyResponse.status}`)
    upsertAutomationExecution(applyBody)
    await selectVoiceDecision(decisionBody.id)
    automationMessage.value =
      applyBody.outcome === 'pending'
        ? `Decision ${decisionBody.id} passed review and is pending the next eligible price.`
        : `Decision ${decisionBody.id} was recorded as ${applyBody.outcome}.`
    if (generation !== automationGeneration) {
      automationMessage.value = `Decision ${decisionBody.id} arrived after Stop and was recorded without execution.`
    }
    await Promise.all([loadPaperAccount(), loadPaperAutomation()])
  } catch (error) {
    try {
      await recordAutomationFailure(
        session.id,
        candleTimestamp,
        `Automated chart analysis failed: ${error.message}`,
      )
      automationMessage.value = 'Analysis failed and the completed candle was recorded as skipped.'
    } catch (recordError) {
      automationError.value = `${error.message} Skip record also failed: ${recordError.message}`
    }
  } finally {
    automationBusy.value = false
  }
}

function queueCompletedCandleForAutomation(completedCandle) {
  const session = automationSession.value
  const candleTimestamp = completedCandle?.timestamp
  if (!session?.active || !candleTimestamp) return
  if (session.symbol !== symbol.value || session.timeframe !== timeframe.value) return
  if (automatedCandleTimestamps.has(candleTimestamp)) return
  automatedCandleTimestamps.add(candleTimestamp)
  const generation = automationGeneration
  automationQueue = automationQueue
    .then(() => runPaperAutomation(candleTimestamp, session, generation))
    .catch((error) => {
      automationError.value = error.message
    })
}

async function loadDecisionRecords() {
  decisionError.value = ''
  try {
    const query = new URLSearchParams({
      symbol: symbol.value,
      timeframe: timeframe.value,
      limit: '1',
    })
    const [snapshotResponse, decisionResponse] = await Promise.all([
      fetch(`/api/decision-snapshots?${query}`),
      fetch(`/api/decisions?${query}`),
    ])
    const snapshotBody = await snapshotResponse.json()
    const decisionBody = await decisionResponse.json()
    if (!snapshotResponse.ok) {
      throw new Error(snapshotBody.detail ?? `HTTP ${snapshotResponse.status}`)
    }
    if (!decisionResponse.ok) {
      throw new Error(decisionBody.detail ?? `HTTP ${decisionResponse.status}`)
    }
    decisionSnapshot.value = snapshotBody.items?.[0] ?? null
    modelDecision.value = decisionBody.items?.[0] ?? null
    chartCapture.value = modelDecision.value?.chart_analysis
      ? {
          image_data_url: modelDecision.value.chart_analysis.image_url,
          context: modelDecision.value.chart_analysis.context,
        }
      : null
    if (modelDecision.value?.id && !voiceDecisionId.value) {
      await selectVoiceDecision(modelDecision.value.id)
    }
  } catch (error) {
    decisionError.value = `Saved decision records unavailable: ${error.message}`
  }
}

async function createDecisionSnapshot() {
  snapshotSubmitting.value = true
  decisionError.value = ''
  decisionMessage.value = ''
  try {
    const response = await fetch('/api/decision-snapshots', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: symbol.value,
        timeframe: timeframe.value,
        short_window: appliedShortWindow.value,
        long_window: appliedLongWindow.value,
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    decisionSnapshot.value = body
    modelDecision.value = null
    chartCapture.value = null
    decisionMessage.value =
      body.eligibility.status === 'eligible'
        ? 'Snapshot saved independently. It is ready for a model request.'
        : `Snapshot saved but ineligible: ${body.eligibility.reason}`
  } catch (error) {
    decisionError.value = error.message
  } finally {
    snapshotSubmitting.value = false
  }
}

async function requestModelDecision() {
  if (!decisionSnapshot.value) return
  decisionSubmitting.value = true
  decisionError.value = ''
  decisionMessage.value = ''
  try {
    const response = await fetch('/api/decisions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ snapshot_id: decisionSnapshot.value.id }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    modelDecision.value = body
    await selectVoiceDecision(body.id)
    decisionMessage.value = 'Proposal and backend validation were saved. No order was created.'
  } catch (error) {
    decisionError.value = error.message
  } finally {
    decisionSubmitting.value = false
  }
}

async function askAboutChart() {
  if (!marketChart.value) return
  chartAnalysisSubmitting.value = true
  decisionError.value = ''
  decisionMessage.value = ''
  modelDecision.value = null
  try {
    const capture = await marketChart.value.captureSelectedChart()
    chartCapture.value = capture

    const snapshotResponse = await fetch('/api/decision-snapshots', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: capture.context.symbol,
        timeframe: capture.context.timeframe,
        candle_timestamp: capture.context.cutoff,
        short_window: appliedShortWindow.value,
        long_window: appliedLongWindow.value,
      }),
    })
    const snapshotBody = await snapshotResponse.json()
    if (!snapshotResponse.ok) {
      throw new Error(snapshotBody.detail ?? `HTTP ${snapshotResponse.status}`)
    }
    decisionSnapshot.value = snapshotBody
    if (snapshotBody.eligibility.status !== 'eligible') {
      throw new Error(`Selected chart snapshot is ineligible: ${snapshotBody.eligibility.reason}`)
    }

    const response = await fetch('/api/decisions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        snapshot_id: snapshotBody.id,
        chart_image: capture.image_data_url,
        chart_context: { ...capture.context, snapshot_id: snapshotBody.id },
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    modelDecision.value = body
    await selectVoiceDecision(body.id)
    chartCapture.value = {
      image_data_url: capture.image_data_url,
      context: body.chart_analysis?.context ?? capture.context,
    }
    decisionMessage.value =
      'Chart questions, screenshot, and backend comparison were saved. No order was created.'
  } catch (error) {
    decisionError.value = error.message
  } finally {
    chartAnalysisSubmitting.value = false
  }
}

async function sendPaperAction(action, { retry = false } = {}) {
  paperError.value = ''
  paperFeedback.value = ''
  let payload
  if (retry) {
    payload = lastPaperRequest.value
    if (!payload) return
  } else {
    payload = {
      request_id: paperRequestId(),
      action,
      symbol: symbol.value,
      quantity: ['buy', 'sell'].includes(action) ? Number(paperQuantity.value) : null,
    }
    if (['buy', 'sell', 'close'].includes(action)) {
      lastPaperRequest.value = { ...payload }
    }
  }

  paperSubmitting.value = true
  try {
    const response = await fetch('/api/paper/actions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    if (body.outcome === 'no_order') {
      paperFeedback.value = body.reason
    } else {
      paperAccount.value = body.account
      const order = body.order
      if (body.idempotent_replay) {
        paperFeedback.value = `Retry returned existing order #${order.id}; no duplicate was created.`
      } else if (order.status === 'rejected') {
        paperError.value = order.rejection_reason
      } else {
        paperFeedback.value = `Order #${order.id} is pending the next observed ${order.symbol} price.`
      }
    }
    await loadPaperAccount()
  } catch (error) {
    paperError.value = error.message
  } finally {
    paperSubmitting.value = false
  }
}

function retryLastPaperRequest() {
  return sendPaperAction(lastPaperRequest.value?.action, { retry: true })
}

function closeMarketSocket() {
  socketGeneration += 1
  marketSocket?.close()
  marketSocket = null
}

function applyReplaySymbol() {
  const option = replayOptions.value.find((item) => item.symbol === symbol.value)
  if (!option) return
  replayStart.value = option.first_source_time
  replayEnd.value = option.last_source_time
}

function applyBacktestSymbol() {
  const option = backtestOptions.value.find((item) => item.symbol === backtestSymbol.value)
  if (!option) return
  backtestStart.value = option.first_source_time
  backtestEnd.value = option.last_source_time
  backtestResult.value = null
  backtestMessage.value = ''
}

async function loadBacktestOptions() {
  backtestError.value = ''
  try {
    const response = await fetch('/api/replay/options')
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    backtestOptions.value = body.options ?? []
    if (!backtestOptions.value.length) {
      backtestError.value = 'No recorded observations are available for backtesting.'
      return
    }
    if (!backtestOptions.value.some((item) => item.symbol === backtestSymbol.value)) {
      backtestSymbol.value = backtestOptions.value[0].symbol
    }
    if (!backtestStart.value || !backtestEnd.value) applyBacktestSymbol()
  } catch (error) {
    backtestOptions.value = []
    backtestError.value = `Backtest ranges unavailable: ${error.message}`
  }
}

async function runSmaBacktest() {
  if (backtestValidationError.value || backtestBusy.value) return
  backtestBusy.value = true
  backtestError.value = ''
  backtestMessage.value = 'Replaying recorded observations without look-ahead…'
  backtestResult.value = null
  try {
    const response = await fetch('/api/backtests/sma', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: backtestSymbol.value,
        timeframe: backtestTimeframe.value,
        start: backtestStart.value,
        end: backtestEnd.value,
        short_window: Number(backtestShortWindow.value),
        long_window: Number(backtestLongWindow.value),
        starting_cash: Number(backtestStartingCash.value),
        order_size: Number(backtestOrderSize.value),
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    backtestResult.value = body
    backtestMessage.value =
      `Backtest completed from ${body.data.completed_candle_count} completed candles. ` +
      'The persisted paper account was not changed.'
  } catch (error) {
    backtestError.value = error.message
    backtestMessage.value = ''
  } finally {
    backtestBusy.value = false
  }
}

async function loadReplayOptions() {
  historyStatus.value = 'loading'
  errorMessage.value = ''
  try {
    const response = await fetch('/api/replay/options')
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    const body = await response.json()
    replayOptions.value = body.options ?? []
    feedStatus.value = body.feed_status ?? 'live feed off'
    source.value = 'SQLite recorded session'
    candles.value = []
    coverage.value = null
    latestComplete.value = null
    replayMessage.value = replayOptions.value.length
      ? 'Choose a saved range and start replay.'
      : 'No recorded observations are available.'
    if (replayOptions.value.length) {
      if (!replayOptions.value.some((item) => item.symbol === symbol.value)) {
        symbol.value = replayOptions.value[0].symbol
      }
      applyReplaySymbol()
    }
    historyStatus.value = 'ready'
  } catch (error) {
    historyStatus.value = 'unavailable'
    errorMessage.value = error.message
  }
}

function mergeCandle(candle) {
  const next = [...candles.value]
  const index = next.findIndex((current) => current.timestamp === candle.timestamp)
  if (index === -1) next.push(candle)
  else next[index] = candle
  next.sort((left, right) => left.timestamp.localeCompare(right.timestamp))
  candles.value = next
}

function connectMarketStream() {
  closeMarketSocket()
  const generation = ++socketGeneration
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const query = new URLSearchParams({
    symbol: symbol.value,
    timeframe: timeframe.value,
    short_window: String(appliedShortWindow.value),
    long_window: String(appliedLongWindow.value),
  })
  marketSocket = new WebSocket(`${protocol}//${window.location.host}/api/stream?${query}`)
  streamStatus.value = 'connecting'

  marketSocket.addEventListener('open', () => {
    if (generation === socketGeneration) streamStatus.value = 'connected'
  })
  marketSocket.addEventListener('message', (event) => {
    if (generation !== socketGeneration) return
    const message = JSON.parse(event.data)
    if (message.symbol !== symbol.value || message.interval !== timeframe.value) return

    source.value = message.source
    feedStatus.value = message.feed_status
    lastSourceTime.value = message.source_observation_time
    latestComplete.value = message.complete
    coverage.value = message.coverage
    if (message.moving_averages) movingAverages.value = message.moving_averages
    if (message.configured_indicators) {
      configuredIndicators.value = message.configured_indicators
    }
    if (message.candle) {
      mergeCandle({ ...message.candle, volume_status: message.volume_status })
    }
    queueCompletedCandleForAutomation(message.completed_candle)
    Promise.all([loadPaperAccount(), loadPaperAutomation()])
  })
  marketSocket.addEventListener('close', () => {
    if (generation === socketGeneration) streamStatus.value = 'disconnected'
  })
  marketSocket.addEventListener('error', () => {
    if (generation === socketGeneration) streamStatus.value = 'unavailable'
  })
}

function startReplay() {
  closeMarketSocket()
  candles.value = []
  movingAverages.value = {
    short_window: appliedShortWindow.value,
    long_window: appliedLongWindow.value,
    points: [],
  }
  configuredIndicators.value = configuredIndicators.value.map((item) => ({
    ...item,
    points: [],
  }))
  coverage.value = null
  latestComplete.value = null
  replayPosition.value = 0
  replayTotal.value = 0
  replayObservationTime.value = null
  replayReceiptTime.value = null
  replayMessage.value = ''
  replayStatus.value = 'starting'
  source.value = 'SQLite recorded session'
  feedStatus.value = 'live feed off — replay'

  const generation = ++socketGeneration
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const query = new URLSearchParams({
    symbol: symbol.value,
    timeframe: timeframe.value,
    start: replayStart.value,
    end: replayEnd.value,
    speed: replaySpeed.value,
    short_window: String(appliedShortWindow.value),
    long_window: String(appliedLongWindow.value),
  })
  marketSocket = new WebSocket(`${protocol}//${window.location.host}/api/replay?${query}`)
  streamStatus.value = 'connecting'

  marketSocket.addEventListener('open', () => {
    if (generation === socketGeneration) {
      streamStatus.value = 'connected'
      replayStatus.value = 'running'
    }
  })
  marketSocket.addEventListener('message', (event) => {
    if (generation !== socketGeneration) return
    const message = JSON.parse(event.data)
    if (message.symbol !== symbol.value || message.interval !== timeframe.value) return

    replayStatus.value = message.replay_status
    replayPosition.value = message.position ?? replayPosition.value
    replayTotal.value = message.total ?? replayTotal.value
    replayObservationTime.value =
      message.replay_observation_time ?? replayObservationTime.value
    replayReceiptTime.value = message.replay_receipt_time ?? replayReceiptTime.value
    replayMessage.value = message.message ?? ''
    source.value = message.source ?? source.value
    feedStatus.value = message.feed_status ?? feedStatus.value
    latestComplete.value = message.complete ?? latestComplete.value
    coverage.value = message.coverage ?? coverage.value
    if (message.moving_averages) movingAverages.value = message.moving_averages
    if (message.configured_indicators) {
      configuredIndicators.value = message.configured_indicators
    }
    if (message.candle) {
      mergeCandle({ ...message.candle, volume_status: message.volume_status })
    }
    queueCompletedCandleForAutomation(message.completed_candle)
    Promise.all([loadPaperAccount(), loadPaperAutomation()])
  })
  marketSocket.addEventListener('close', () => {
    if (generation === socketGeneration) streamStatus.value = 'disconnected'
  })
  marketSocket.addEventListener('error', () => {
    if (generation === socketGeneration) {
      streamStatus.value = 'unavailable'
      replayStatus.value = 'unavailable'
    }
  })
}

function applySmaWindows() {
  if (smaWindowError.value) return
  appliedShortWindow.value = Number(shortWindowInput.value)
  appliedLongWindow.value = Number(longWindowInput.value)
  if (mode.value === 'replay') startReplay()
  else refreshWorkstation()
}

async function createChartIndicator() {
  indicatorFormError.value = ''
  indicatorFormMessage.value = ''
  savingIndicator.value = true
  try {
    const response = await fetch('/api/indicators', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        symbol: symbol.value,
        timeframe: timeframe.value,
        type: indicatorTypeInput.value,
        name: indicatorNameInput.value,
        settings: { window: Number(indicatorWindowInput.value) },
      }),
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)

    indicatorFormMessage.value = `${body.name} saved in SQLite.`
    indicatorNameInput.value = ''
    await loadIndicatorConfigurations()
    if (mode.value === 'replay') startReplay()
    else refreshWorkstation()
  } catch (error) {
    indicatorFormError.value = error.message
  } finally {
    savingIndicator.value = false
  }
}

async function removeChartIndicator(indicatorId) {
  if (removingIndicatorId.value !== null) return
  const indicator = configuredIndicators.value.find((item) => item.id === indicatorId)
  if (!indicator) return
  indicatorFormError.value = ''
  indicatorFormMessage.value = ''
  removingIndicatorId.value = indicatorId
  try {
    const query = new URLSearchParams({ symbol: symbol.value, timeframe: timeframe.value })
    const response = await fetch(`/api/indicators/${indicatorId}?${query}`, {
      method: 'DELETE',
    })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`)
    configuredIndicators.value = configuredIndicators.value.filter(
      (item) => item.id !== indicatorId,
    )
    indicatorFormMessage.value = `${body.deleted.name} removed from ${symbol.value} ${timeframeLabel.value}.`
  } catch (error) {
    indicatorFormError.value = `Indicator could not be removed: ${error.message}`
  } finally {
    removingIndicatorId.value = null
  }
}

async function refreshWorkstation() {
  closeMarketSocket()
  if (mode.value === 'replay') {
    await Promise.all([checkBackend(), loadReplayOptions(), loadBacktestOptions(), loadIndicatorTypes()])
    await Promise.all([
      loadIndicatorConfigurations(),
      loadPaperAccount(),
      loadDecisionRecords(),
      loadPaperAutomation(),
    ])
    if (automationActive.value) seedAutomatedCandleTimestamps()
    streamStatus.value = 'disconnected'
    replayStatus.value = 'idle'
    return
  }
  await Promise.all([
    checkBackend(),
    loadBacktestOptions(),
    loadIndicatorTypes(),
    loadHistory(),
    loadPaperAccount(),
    loadDecisionRecords(),
    loadPaperAutomation(),
  ])
  if (automationActive.value) seedAutomatedCandleTimestamps()
  connectMarketStream()
}

watch(mode, refreshWorkstation)
watch(timeframe, () => {
  if (mode.value === 'live') refreshWorkstation()
  else {
    closeMarketSocket()
    candles.value = []
    replayStatus.value = 'idle'
    replayMessage.value = 'Timeframe changed. Start replay to apply it.'
    loadIndicatorConfigurations()
  }
})
watch(currentPage, (page) => {
  if (page === 'chart') {
    nextTick(() => marketChart.value?.refreshLayout())
  }
})

onMounted(() => {
  syncPageFromHash()
  window.addEventListener('hashchange', syncPageFromHash)
  refreshWorkstation()
  ageTimer = window.setInterval(() => {
    ageTick.value += 1
  }, 1000)
})

onBeforeUnmount(() => {
  voiceConversation?.cleanup()
  closeMarketSocket()
  window.clearInterval(ageTimer)
  window.removeEventListener('hashchange', syncPageFromHash)
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <span class="brand-mark">A4</span>
        <div>
          <strong>Market Workstation</strong>
          <span>Simulated trading</span>
        </div>
      </div>
      <div class="connection-group">
        <label class="mode-control">
          <span>Mode</span>
          <select v-model="mode" aria-label="Dashboard mode">
            <option value="live">Live</option>
            <option value="replay">Replay</option>
          </select>
        </label>
        <span class="connection" :class="`connection-${backendStatus}`">
          <i></i>
          API {{ backendStatus }}
        </span>
        <button type="button" @click="refreshWorkstation">Refresh data</button>
      </div>
    </header>

    <main>
      <nav class="workspace-tabs" aria-label="Workstation pages">
        <a href="#chart-workstation" :aria-current="currentPage === 'chart' ? 'page' : undefined">
          Chart workstation
        </a>
        <a href="#watchlist-agents" :aria-current="currentPage === 'agents' ? 'page' : undefined">
          Watchlist agents
        </a>
        <a href="#sma-backtest" :aria-current="currentPage === 'backtest' ? 'page' : undefined">
          SMA backtest
        </a>
      </nav>

      <section v-if="currentPage === 'chart'" class="page-heading">
        <div>
          <h1>Chart workstation</h1>
          <p>
            <template v-if="mode === 'replay'">
              Recorded observations replayed in receipt order.
            </template>
            <template v-else>
              Live Yahoo candles with feed and interval status.
            </template>
          </p>
        </div>
        <dl class="status-grid">
          <div><dt>Instrument</dt><dd>{{ symbol }}</dd></div>
          <div>
            <dt>Interval</dt>
            <dd>
              <select v-model="timeframe" aria-label="Candle timeframe">
                <option v-for="option in timeframeOptions" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </dd>
          </div>
          <div><dt>Source</dt><dd>{{ source }}</dd></div>
          <div>
            <dt>{{ mode === 'replay' ? 'Replay observation' : 'Observation age' }}</dt>
            <dd>{{ observationDisplay }}</dd>
          </div>
          <div>
            <dt>Upstream feed</dt>
            <dd class="status-value" :class="`feed-${feedStatus.replaceAll(' ', '-')}`">
              {{ feedStatus }}
            </dd>
          </div>
          <div><dt>FastAPI stream</dt><dd>{{ streamStatus }}</dd></div>
        </dl>
      </section>

      <section v-else-if="currentPage === 'agents'" class="agents-page-heading">
        <div>
          <h1>Watchlist agents</h1>
          <p>Review model decisions, safeguards, and simulated outcomes.</p>
        </div>
        <a href="#chart-workstation">← Chart workstation</a>
      </section>

      <section v-else class="backtest-page-heading">
        <div>
          <h1>SMA backtest</h1>
          <p>Evaluate completed-candle SMA crossovers without look-ahead.</p>
        </div>
        <span class="simulation-badge">Read-only market data · simulated trades</span>
      </section>

      <section v-show="currentPage === 'backtest'" class="backtest-page" aria-labelledby="backtest-title">
        <section class="backtest-card backtest-controls-card">
          <header>
            <div>
              <h2 id="backtest-title">Historical SMA strategy</h2>
              <p>Upward crossovers buy; downward crossovers close. Fills use the next candle open.</p>
            </div>
            <strong>{{ backtestResult ? 'Complete' : 'Ready' }}</strong>
          </header>

          <div class="backtest-fields">
            <label>
              <span>Recorded symbol</span>
              <select v-model="backtestSymbol" aria-label="Backtest symbol" @change="applyBacktestSymbol">
                <option v-for="option in backtestOptions" :key="option.symbol" :value="option.symbol">
                  {{ option.symbol }} · {{ option.observation_count }} observations
                </option>
              </select>
            </label>
            <label>
              <span>Timeframe</span>
              <select v-model="backtestTimeframe" aria-label="Backtest timeframe">
                <option v-for="option in timeframeOptions" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </select>
            </label>
            <label>
              <span>Start UTC</span>
              <input v-model="backtestStart" aria-label="Backtest start UTC" type="text" />
            </label>
            <label>
              <span>End UTC</span>
              <input v-model="backtestEnd" aria-label="Backtest end UTC" type="text" />
            </label>
            <label>
              <span>Short SMA</span>
              <input v-model="backtestShortWindow" aria-label="Backtest short SMA" min="1" step="1" type="number" />
            </label>
            <label>
              <span>Long SMA</span>
              <input v-model="backtestLongWindow" aria-label="Backtest long SMA" min="2" step="1" type="number" />
            </label>
            <label>
              <span>Starting cash</span>
              <input v-model="backtestStartingCash" aria-label="Backtest starting cash" min="0.01" step="0.01" type="number" />
            </label>
            <label>
              <span>Shares per entry</span>
              <input v-model="backtestOrderSize" aria-label="Backtest order size" min="1" step="1" type="number" />
            </label>
            <button
              type="button"
              :disabled="backtestBusy || Boolean(backtestValidationError) || backtestOptions.length === 0"
              @click="runSmaBacktest"
            >
              {{ backtestBusy ? 'Running…' : 'Run historical backtest' }}
            </button>
          </div>

          <p v-if="backtestValidationError" class="backtest-validation invalid">
            {{ backtestValidationError }}
          </p>
          <p v-if="backtestError" class="decision-feedback invalid" aria-live="assertive">
            {{ backtestError }}
          </p>
          <p v-else-if="backtestMessage" class="decision-feedback" aria-live="polite">
            {{ backtestMessage }}
          </p>
        </section>

        <template v-if="backtestResult">
          <section class="backtest-card backtest-results" aria-labelledby="backtest-performance-title">
            <header>
              <div>
                <p class="eyebrow">Recorded result · {{ backtestResult.symbol }} {{ backtestResult.timeframe }}</p>
                <h2 id="backtest-performance-title">Performance summary</h2>
              </div>
              <strong :class="backtestResult.performance.net_profit >= 0 ? 'backtest-positive' : 'backtest-negative'">
                {{ formatMoney(backtestResult.performance.net_profit) }}
              </strong>
            </header>
            <dl class="backtest-summary">
              <div><dt>Starting cash</dt><dd>{{ formatMoney(backtestResult.performance.starting_cash) }}</dd></div>
              <div><dt>Ending equity</dt><dd>{{ formatMoney(backtestResult.performance.ending_equity) }}</dd></div>
              <div><dt>Total return</dt><dd>{{ formatPercent(backtestResult.performance.total_return_pct) }}</dd></div>
              <div><dt>Max drawdown</dt><dd>{{ formatPercent(backtestResult.performance.max_drawdown_pct) }}</dd></div>
              <div><dt>Realized P&amp;L</dt><dd>{{ formatMoney(backtestResult.performance.realized_pnl) }}</dd></div>
              <div><dt>Unrealized P&amp;L</dt><dd>{{ formatMoney(backtestResult.performance.unrealized_pnl) }}</dd></div>
              <div><dt>Ending position</dt><dd>{{ backtestResult.performance.ending_shares }} shares</dd></div>
              <div><dt>Trades / round trips</dt><dd>{{ backtestResult.performance.trade_count }} / {{ backtestResult.performance.completed_round_trips }}</dd></div>
              <div><dt>Win rate</dt><dd>{{ formatPercent(backtestResult.performance.win_rate_pct) }}</dd></div>
              <div><dt>Completed candles</dt><dd>{{ backtestResult.data.completed_candle_count }}</dd></div>
            </dl>
          </section>

          <section class="backtest-card" aria-labelledby="backtest-trades-title">
            <header>
              <div>
                <h2 id="backtest-trades-title">Simulated trades</h2>
              </div>
              <strong>{{ backtestResult.trades.length }} fills</strong>
            </header>
            <p v-if="backtestResult.trades.length === 0">
              No trade filled in this range. The SMA warm-up, crossover timing, cash, or available
              next candle may have prevented an entry.
            </p>
            <div v-else class="order-table-wrap">
              <table class="backtest-table">
                <thead>
                  <tr>
                    <th>#</th><th>Signal</th><th>Decision time</th><th>Side</th><th>Fill time</th>
                    <th>Price</th><th>Shares</th><th>Cash after</th><th>Realized</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="trade in backtestResult.trades" :key="trade.number">
                    <td>{{ trade.number }}</td>
                    <td>{{ trade.signal }}</td>
                    <td>{{ trade.signal_time }}</td>
                    <td><strong>{{ trade.side }}</strong></td>
                    <td>{{ trade.fill_time }}</td>
                    <td>{{ formatMoney(trade.price) }}</td>
                    <td>{{ trade.quantity }}</td>
                    <td>{{ formatMoney(trade.cash_after) }}</td>
                    <td>{{ formatMoney(trade.realized_pnl) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p v-if="backtestResult.pending_signal" class="backtest-pending">
              <strong>Unfilled final signal:</strong> {{ backtestResult.pending_signal.signal }} at
              {{ backtestResult.pending_signal.signal_time }}. {{ backtestResult.pending_signal.reason }}
            </p>
          </section>

          <section class="backtest-result-grid">
            <article class="backtest-card">
              <h2>Assumptions</h2>
              <ul>
                <li v-for="assumption in backtestResult.assumptions" :key="assumption">{{ assumption }}</li>
              </ul>
            </article>
            <article class="backtest-card">
              <h2>What the result means</h2>
              <p><strong>Establishes:</strong> {{ backtestResult.interpretation.establishes }}</p>
              <p><strong>Leaves uncertain:</strong> {{ backtestResult.interpretation.uncertain }}</p>
            </article>
          </section>

          <details class="backtest-card backtest-equity-log">
            <summary>
              <strong>Equity history</strong>
              <span>{{ backtestResult.equity_curve.length }} completed-candle valuations</span>
            </summary>
            <div class="order-table-wrap">
              <table class="backtest-table">
                <thead>
                  <tr><th>Time</th><th>Close</th><th>Cash</th><th>Shares</th><th>Equity</th><th>Drawdown</th><th>Signal</th></tr>
                </thead>
                <tbody>
                  <tr v-for="point in backtestResult.equity_curve" :key="point.timestamp">
                    <td>{{ point.timestamp }}</td>
                    <td>{{ formatMoney(point.close) }}</td>
                    <td>{{ formatMoney(point.cash) }}</td>
                    <td>{{ point.shares }}</td>
                    <td>{{ formatMoney(point.equity) }}</td>
                    <td>{{ formatPercent(point.drawdown_pct) }}</td>
                    <td>{{ point.signal ?? '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </template>
      </section>

      <div v-show="currentPage === 'agents'" class="agents-page">
      <section class="agents-monitor-card" aria-labelledby="agents-monitor-title">
        <header class="agents-monitor-heading">
          <div>
            <h2 id="agents-monitor-title">Agent monitor</h2>
            <p>Run one checked review or monitor each new completed candle.</p>
          </div>
          <strong :class="automationActive ? 'automation-on' : 'automation-off'">
            {{ automationActive ? 'Running' : 'Stopped' }}
          </strong>
        </header>

        <div class="agents-monitor-controls">
          <fieldset>
            <legend>Paper order</legend>
            <label>
              <span>Shares</span>
              <input
                v-model="paperQuantity"
                aria-label="Monitor paper order quantity"
                type="number"
                min="1"
                step="1"
              />
            </label>
            <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('buy')">Buy</button>
            <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('sell')">Sell</button>
            <button
              type="button"
              :disabled="paperSubmitting || paperAccount.shares_held === 0"
              @click="sendPaperAction('close')"
            >
              Close
            </button>
          </fieldset>
          <fieldset>
            <legend>Agent review</legend>
            <button
              type="button"
              aria-label="Ask about chart"
              :disabled="chartAnalysisSubmitting || historyStatus !== 'ready'"
              @click="askAboutChart"
            >
              {{ chartAnalysisSubmitting ? 'Reviewing…' : 'Run once' }}
            </button>
            <button
              type="button"
              aria-label="Start paper automation"
              :disabled="automationActive"
              @click="startPaperAutomation"
            >
              Start
            </button>
            <button
              type="button"
              class="secondary"
              aria-label="Stop paper automation"
              :disabled="!automationActive"
              @click="stopPaperAutomation"
            >
              Stop
            </button>
          </fieldset>
        </div>

        <dl class="agents-account-strip paper-balances">
          <div><dt>Cash</dt><dd>{{ formatMoney(paperAccount.cash_balance) }}</dd></div>
          <div><dt>{{ symbol }} shares</dt><dd>{{ paperAccount.shares_held }}</dd></div>
          <div><dt>Fills</dt><dd>{{ paperFillCount }}</dd></div>
          <div><dt>Source</dt><dd>{{ mode === 'replay' ? 'Recorded' : 'Live' }}</dd></div>
        </dl>
        <p v-if="paperError || automationError || decisionError" class="decision-feedback invalid" aria-live="polite">
          {{ paperError || automationError || decisionError }}
        </p>
        <p v-else-if="paperFeedback || automationMessage || decisionMessage" class="decision-feedback" aria-live="polite">
          {{ paperFeedback || automationMessage || decisionMessage }}
        </p>
      </section>

      <div class="agents-run-status" aria-live="polite">
        <strong>{{ automationActive ? 'Running' : 'Ready' }}</strong>
        <span>{{ assessmentTimestamp ?? 'No completed candle selected' }}</span>
        <span>{{ automationExecutions.length }} reviewed run{{ automationExecutions.length === 1 ? '' : 's' }}</span>
      </div>

      <section class="agents-overview-grid">
        <section class="scanner-watchlist" aria-labelledby="scanner-watchlist-title">
          <header>
            <h2 id="scanner-watchlist-title">Scanner watchlist</h2>
            <span>{{ scannerWatchlistRows.length }} ticker{{ scannerWatchlistRows.length === 1 ? '' : 's' }}</span>
          </header>
          <div class="scanner-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Close 1</th>
                  <th>Close 2</th>
                  <th>Change</th>
                  <th>Scanner</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in scannerWatchlistRows"
                  :key="row.ticker"
                  :class="{ 'scanner-selected-row': row.ticker === symbol }"
                >
                  <td><strong>{{ row.ticker }}</strong><small>{{ row.source }}</small></td>
                  <td>{{ formatScannerPrice(row.close1) }}</td>
                  <td>{{ formatScannerPrice(row.close2) }}</td>
                  <td :class="row.change == null ? '' : row.change >= 0 ? 'scanner-positive' : 'scanner-negative'">
                    {{ formatScannerChange(row.change) }}
                  </td>
                  <td><span :class="`scanner-state scanner-${row.scanner.toLowerCase()}`">{{ row.scanner }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <footer>The scanner compares the two latest completed closing prices.</footer>
        </section>

        <section class="agents-chart-assessment" aria-labelledby="agents-assessment-title">
          <header>
            <h2 id="agents-assessment-title">Chart assessment</h2>
            <strong>{{ symbol }}</strong>
          </header>
          <div v-if="modelDecision" class="assessment-summary">
            <div>
              <h3>
                {{ assessmentAction.toUpperCase() }}
                <span v-if="assessmentConfidence != null">(confidence: {{ assessmentConfidence.toFixed(2) }})</span>
              </h3>
              <p>
                {{ modelDecision.validation_status.replaceAll('_', ' ') }} ·
                {{ decisionSnapshot?.indicators?.crossover ?? 'no confirmed crossover' }}
              </p>
            </div>
            <span>{{ assessmentTimestamp }}</span>
          </div>
          <p v-else class="assessment-empty">Run a completed-candle review to create the chart assessment.</p>
          <figure v-if="chartCapture" class="assessment-chart">
            <img
              :src="chartCapture.image_data_url"
              :alt="`Saved ${chartCapture.context.symbol} chart assessment through ${chartCapture.context.cutoff}`"
            />
            <figcaption>
              {{ chartCapture.context.symbol }} · {{ chartCapture.context.timeframe }} ·
              {{ chartCapture.context.candle_count }} candles
            </figcaption>
          </figure>
          <dl v-if="modelDecision" class="assessment-facts">
            <div>
              <dt>Reviewer</dt>
              <dd>{{ modelDecision.agent_review?.reviewer?.verdict?.replaceAll('_', ' ') ?? 'not available' }}</dd>
            </div>
            <div>
              <dt>Python check</dt>
              <dd>{{ modelDecision.agent_review?.final_check?.status?.replaceAll('_', ' ') ?? modelDecision.validation_status.replaceAll('_', ' ') }}</dd>
            </div>
            <div>
              <dt>Visual / Python</dt>
              <dd>{{ modelDecision.chart_analysis?.crossover_validation?.replaceAll('_', ' ') ?? 'not compared' }}</dd>
            </div>
          </dl>
          <button
            v-if="modelDecision?.id"
            type="button"
            class="assessment-voice-button"
            @click="selectVoiceDecision(modelDecision.id)"
          >
            Discuss this decision
          </button>
        </section>
      </section>

      <details class="agents-records">
        <summary>Detailed account and decision records</summary>
      <section class="paper-trading" aria-labelledby="paper-trading-title">
        <header>
          <div>
            <p class="eyebrow">Local simulation · zero fees</p>
            <h2 id="paper-trading-title">Paper account</h2>
            <p>{{ paperAccount.fill_rule }}</p>
          </div>
          <span class="simulation-badge">No real orders</span>
        </header>

        <dl class="paper-balances">
          <div>
            <dt>Cash balance</dt>
            <dd>{{ formatMoney(paperAccount.cash_balance) }}</dd>
          </div>
          <div>
            <dt>{{ symbol }} shares held</dt>
            <dd>{{ paperAccount.shares_held }}</dd>
          </div>
          <div>
            <dt>Persisted fills</dt>
            <dd>{{ paperFillCount }}</dd>
          </div>
        </dl>

        <div class="paper-actions">
          <label>
            <span>Whole shares</span>
            <input
              v-model="paperQuantity"
              aria-label="Paper order quantity"
              type="number"
              min="1"
              step="1"
            />
          </label>
          <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('buy')">
            Buy
          </button>
          <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('sell')">
            Sell
          </button>
          <button
            type="button"
            :disabled="paperSubmitting || paperAccount.shares_held === 0"
            @click="sendPaperAction('close')"
          >
            Close position
          </button>
          <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('hold')">
            Hold
          </button>
          <button type="button" :disabled="paperSubmitting" @click="sendPaperAction('wait')">
            Wait
          </button>
          <button
            type="button"
            class="secondary"
            :disabled="paperSubmitting || !lastPaperRequest"
            @click="retryLastPaperRequest"
          >
            Retry last request
          </button>
        </div>
        <p v-if="paperError" class="paper-feedback invalid" aria-live="polite">
          {{ paperError }}
        </p>
        <p v-else-if="paperFeedback" class="paper-feedback" aria-live="polite">
          {{ paperFeedback }}
        </p>

        <div class="order-history">
          <h3>Order history</h3>
          <p v-if="paperAccount.orders.length === 0">No paper orders submitted.</p>
          <div v-else class="order-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Order</th>
                  <th>Submitted</th>
                  <th>Side</th>
                  <th>Quantity</th>
                  <th>Status</th>
                  <th>Fill</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="order in paperAccount.orders" :key="order.id">
                  <td>#{{ order.id }}</td>
                  <td>{{ formatOrderTime(order.submission_time) }}</td>
                  <td>{{ order.requested_action }}</td>
                  <td>{{ order.quantity ?? order.requested_quantity ?? '—' }}</td>
                  <td>
                    <strong :class="`order-${order.status}`">{{ order.status }}</strong>
                    <small v-if="order.rejection_reason">{{ order.rejection_reason }}</small>
                  </td>
                  <td>
                    <template v-if="order.fill">
                      {{ formatMoney(order.fill.price) }} · observation
                      #{{ order.fill.market_observation_id }}
                    </template>
                    <template v-else>—</template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="pnl-history" aria-label="Profit and loss history">
          <div>
            <h3>Profit and loss history</h3>
            <p>Weighted average purchase cost · completed-candle valuations</p>
          </div>
          <p v-if="paperAccount.pnl_history.length === 0">
            No P&amp;L events recorded for {{ symbol }}.
          </p>
          <div v-else class="order-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Event</th>
                  <th>Time</th>
                  <th>Price source</th>
                  <th>Price</th>
                  <th>Cash</th>
                  <th>Shares</th>
                  <th>Average cost</th>
                  <th>Realized</th>
                  <th>Unrealized</th>
                  <th>Total P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="entry in paperAccount.pnl_history" :key="entry.id">
                  <td>{{ entry.event_label }}</td>
                  <td>{{ formatOrderTime(entry.event_time) }}</td>
                  <td>{{ entry.price_source }}</td>
                  <td>{{ entry.valuation_status === 'available' ? formatMoney(entry.price) : 'Unavailable' }}</td>
                  <td>{{ formatMoney(entry.cash_balance) }}</td>
                  <td>{{ entry.position_quantity }}</td>
                  <td>{{ formatPnl(entry.average_cost) }}</td>
                  <td>{{ formatMoney(entry.realized_pnl) }}</td>
                  <td>{{ formatPnl(entry.unrealized_pnl) }}</td>
                  <td>{{ formatPnl(entry.total_pnl) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section class="decision-panel" aria-labelledby="decision-panel-title">
        <header>
          <div>
            <p class="eyebrow">Reviewed automation</p>
            <h2 id="decision-panel-title">Watchlist agents and chart assessment</h2>
            <p>Automation acts only when the reviewer and Python safeguards approve.</p>
          </div>
          <span class="simulation-badge">Simulated orders only</span>
        </header>

        <section class="automation-panel" aria-labelledby="automation-title">
          <div class="automation-heading">
            <div>
              <span class="decision-label">One checked run per new completed candle</span>
              <h3 id="automation-title">Paper automation</h3>
            </div>
            <strong :class="automationActive ? 'automation-on' : 'automation-off'">
              {{ automationActive ? 'On' : 'Off' }}
            </strong>
          </div>
          <div class="automation-controls">
            <button
              type="button"
              :disabled="automationActive"
              @click="startPaperAutomation"
            >
              Start paper automation
            </button>
            <button
              type="button"
              class="secondary"
              :disabled="!automationActive"
              @click="stopPaperAutomation"
            >
              Stop paper automation
            </button>
            <span v-if="automationBusy" class="automation-busy">Reviewing a frozen chart…</span>
          </div>
          <p v-if="automationError" class="decision-feedback invalid" aria-live="polite">
            {{ automationError }}
          </p>
          <p v-else-if="automationMessage" class="decision-feedback" aria-live="polite">
            {{ automationMessage }}
          </p>

          <p class="automation-outcome-note">
            <strong>Skipped is a safe outcome.</strong>
            The review completed, but a safeguard intentionally created no simulated order.
          </p>

          <details class="automation-log">
            <summary>
              <span>
                <strong>Decision log</strong>
                <small>
                  {{ automationExecutions.length }} reviewed run{{ automationExecutions.length === 1 ? '' : 's' }}
                </small>
              </span>
            </summary>
            <div class="automation-traces" aria-label="Paper automation decision traces">
              <p v-if="automationExecutions.length === 0">
                No automated completed-candle decisions have been handled.
              </p>
              <article v-for="execution in automationExecutions" :key="execution.id">
              <div class="automation-trace-title">
                <div>
                  <span class="decision-label">Decision ID</span>
                  <strong>{{ execution.decision_id ?? 'Analysis failed before decision' }}</strong>
                </div>
                <strong
                  :class="`execution-${execution.outcome}`"
                  :title="execution.outcome === 'skipped' ? 'Review completed; safeguards created no simulated order.' : undefined"
                >
                  {{ execution.outcome }}
                </strong>
              </div>
              <p class="record-id">
                {{ execution.symbol }} · {{ execution.timeframe }} ·
                {{ execution.candle_timestamp }} · {{ execution.provider_mode ?? 'no provider reply' }}
              </p>
              <ol>
                <li>
                  <strong>Crossover</strong>
                  {{ execution.trace.crossover ?? 'unavailable' }}
                </li>
                <li>
                  <strong>Analyst proposal</strong>
                  {{ execution.trace.proposal?.toUpperCase() ?? 'none' }}
                </li>
                <li>
                  <strong>Reviewer</strong>
                  {{ execution.trace.reviewer_verdict?.replaceAll('_', ' ') ?? 'no verdict' }}
                </li>
                <li>
                  <strong>Python check</strong>
                  {{ execution.trace.python_validation?.replaceAll('_', ' ') ?? 'not run' }}
                </li>
                <li>
                  <strong>Paper result</strong>
                  {{ execution.reason }}
                  <template v-if="execution.order">
                    Order #{{ execution.order.id }} · {{ execution.order.status }}
                    <template v-if="execution.order.fill">
                      · fill {{ formatMoney(execution.order.fill.price) }}
                    </template>
                  </template>
                </li>
              </ol>
              <p>
                <strong>Resulting account:</strong>
                {{ execution.resulting_account.cash_balance == null ? 'Unavailable' : formatMoney(execution.resulting_account.cash_balance) }}
                cash ·
                {{ execution.resulting_account.position_quantity ?? '—' }} {{ execution.symbol }} shares
              </p>
              <button
                v-if="execution.decision_id"
                type="button"
                class="voice-select-button"
                @click="selectVoiceDecision(execution.decision_id)"
              >
                Discuss this decision
              </button>
              </article>
            </div>
          </details>
        </section>

        <div class="decision-actions">
          <button type="button" :disabled="snapshotSubmitting" @click="createDecisionSnapshot">
            {{ snapshotSubmitting ? 'Saving snapshot…' : 'Save latest completed snapshot' }}
          </button>
          <button
            type="button"
            class="secondary"
            :disabled="decisionSubmitting || !decisionSnapshot"
            @click="requestModelDecision"
          >
            {{ decisionSubmitting ? 'Requesting…' : 'Request model proposal' }}
          </button>
          <button
            type="button"
            class="chart-question-button"
            :disabled="chartAnalysisSubmitting || historyStatus !== 'ready'"
            @click="askAboutChart"
          >
            {{ chartAnalysisSubmitting ? 'Capturing and asking…' : 'Ask about chart' }}
          </button>
        </div>

        <p v-if="decisionError" class="decision-feedback invalid" aria-live="polite">
          {{ decisionError }}
        </p>
        <p v-else-if="decisionMessage" class="decision-feedback" aria-live="polite">
          {{ decisionMessage }}
        </p>

        <figure v-if="chartCapture" class="chart-capture-preview">
          <img
            :src="chartCapture.image_data_url"
            :alt="`Frozen ${chartCapture.context.symbol} ${chartCapture.context.timeframe} chart through ${chartCapture.context.cutoff}`"
          />
          <figcaption>
            <strong>Frozen chart evidence</strong>
            <span>
              {{ chartCapture.context.symbol }} · {{ chartCapture.context.timeframe }} · cutoff
              {{ chartCapture.context.cutoff }}
            </span>
            <span>
              {{ chartCapture.context.range_from }} through {{ chartCapture.context.range_to }} ·
              {{ chartCapture.context.candle_count }} candles
            </span>
          </figcaption>
        </figure>

        <div v-if="decisionSnapshot" class="decision-snapshot" aria-label="Saved decision snapshot">
          <div class="decision-card-heading">
            <div>
              <span class="decision-label">Backend snapshot</span>
              <h3>{{ decisionSnapshot.symbol }} · {{ decisionSnapshot.timeframe }}</h3>
            </div>
            <strong :class="`eligibility-${decisionSnapshot.eligibility.status}`">
              {{ decisionSnapshot.eligibility.status }}
            </strong>
          </div>
          <p class="record-id">{{ decisionSnapshot.id }}</p>
          <dl class="decision-facts">
            <div>
              <dt>Market data</dt>
              <dd>{{ decisionSnapshot.market_data.label }}</dd>
            </div>
            <div>
              <dt>Completed candle</dt>
              <dd>
                {{ decisionSnapshot.market_data.candle?.timestamp ?? 'Unavailable' }} · close
                {{ decisionSnapshot.market_data.candle?.close ?? '—' }}
              </dd>
            </div>
            <div>
              <dt>Two SMAs</dt>
              <dd>
                SMA({{ decisionSnapshot.indicators.short_sma.window }})
                {{ decisionSnapshot.indicators.short_sma.value ?? 'unavailable' }} · SMA({{
                  decisionSnapshot.indicators.long_sma.window
                }}) {{ decisionSnapshot.indicators.long_sma.value ?? 'unavailable' }}
              </dd>
            </div>
            <div>
              <dt>Crossover</dt>
              <dd>{{ decisionSnapshot.indicators.crossover }}</dd>
            </div>
            <div>
              <dt>Simulated account</dt>
              <dd>
                {{ formatMoney(decisionSnapshot.paper_account.cash_balance) }} ·
                {{ decisionSnapshot.paper_account.position_quantity }} shares
              </dd>
            </div>
            <div>
              <dt>Configured order size</dt>
              <dd>{{ decisionSnapshot.paper_account.order_size }} shares</dd>
            </div>
          </dl>
          <p v-if="decisionSnapshot.eligibility.reason" class="decision-feedback invalid">
            {{ decisionSnapshot.eligibility.reason }}
          </p>
        </div>

        <div v-if="modelDecision" class="decision-result" aria-label="Saved model decision">
          <div class="proposal-block">
            <span class="decision-label">Model proposal</span>
            <h3>{{ modelDecision.model_proposal.action?.toUpperCase() ?? 'NO PROPOSAL' }}</h3>
            <p>
              {{ modelDecision.model_call.provider }} · {{ modelDecision.model_call.model }} ·
              {{ modelDecision.model_call.mode }}
            </p>
          </div>
          <div class="validation-block">
            <span class="decision-label">Backend validation</span>
            <h3>{{ modelDecision.validation_status.replaceAll('_', ' ') }}</h3>
            <p>{{ modelDecision.status_detail }}</p>
          </div>
          <p class="decision-explanation">
            <strong>Recorded explanation:</strong> {{ modelDecision.explanation }}
          </p>
          <p class="record-id">{{ modelDecision.id }}</p>
          <button
            type="button"
            class="voice-select-button"
            @click="selectVoiceDecision(modelDecision.id)"
          >
            Select for voice
          </button>
        </div>

        <section
          v-if="modelDecision?.agent_review"
          class="agent-review-result"
          aria-labelledby="agent-review-title"
        >
          <div class="decision-card-heading">
            <div>
              <span class="decision-label">Two separate model calls</span>
              <h3 id="agent-review-title">Watchlist agents</h3>
            </div>
            <strong
              :class="modelDecision.agent_review.final_check.eligible ? 'eligibility-eligible' : 'eligibility-ineligible'"
            >
              {{ modelDecision.agent_review.final_check.eligible ? 'eligible' : 'ineligible' }}
            </strong>
          </div>
          <div class="agent-role-grid">
            <article>
              <span class="decision-label">Analyst</span>
              <h3>
                {{ modelDecision.agent_review.analyst.action?.toUpperCase() ?? 'NO PROPOSAL' }}
              </h3>
              <p>
                {{ modelDecision.agent_review.analyst.provider }} ·
                {{ modelDecision.agent_review.analyst.model }} ·
                {{ modelDecision.agent_review.analyst.mode }}
              </p>
              <p v-if="modelDecision.agent_review.analyst.confidence != null">
                Confidence {{ modelDecision.agent_review.analyst.confidence.toFixed(2) }}
              </p>
            </article>
            <article>
              <span class="decision-label">Reviewer</span>
              <h3>
                {{ modelDecision.agent_review.reviewer.verdict?.replaceAll('_', ' ') ?? 'NO VERDICT' }}
              </h3>
              <p>
                {{ modelDecision.agent_review.reviewer.provider }} ·
                {{ modelDecision.agent_review.reviewer.model }} ·
                {{ modelDecision.agent_review.reviewer.mode }}
              </p>
              <p>{{ modelDecision.agent_review.reviewer.detail }}</p>
            </article>
          </div>
          <dl class="review-checks">
            <div>
              <dt>Account check</dt>
              <dd>
                {{ modelDecision.agent_review.backend_checks.account.passed ? 'Pass' : 'Fail' }} ·
                {{ modelDecision.agent_review.backend_checks.account.detail }}
              </dd>
            </div>
            <div>
              <dt>Strategy check</dt>
              <dd>
                {{ modelDecision.agent_review.backend_checks.strategy.passed ? 'Pass' : 'Fail' }} ·
                {{ modelDecision.agent_review.backend_checks.strategy.detail }}
              </dd>
            </div>
          </dl>
          <p class="review-final-detail">
            <strong>Final Python check:</strong>
            {{ modelDecision.agent_review.final_check.status.replaceAll('_', ' ') }} ·
            {{ modelDecision.agent_review.final_check.detail }}
          </p>
        </section>

        <section
          v-if="modelDecision?.chart_analysis"
          class="chart-analysis-result"
          aria-labelledby="chart-analysis-title"
        >
          <div class="decision-card-heading">
            <div>
              <span class="decision-label">Named choice answers</span>
              <h3 id="chart-analysis-title">Chart assessment</h3>
            </div>
            <strong
              :class="modelDecision.chart_analysis.automation_eligible ? 'eligibility-eligible' : 'eligibility-ineligible'"
            >
              {{ modelDecision.chart_analysis.automation_eligible ? 'eligible' : 'analysis only' }}
            </strong>
          </div>
          <dl class="chart-question-list">
            <div
              v-for="question in modelDecision.chart_analysis.questions"
              :key="question.name"
            >
              <dt>{{ question.text }}</dt>
              <dd>
                {{ modelDecision.chart_analysis.answers[question.name]?.choice ?? 'No valid answer' }}
                <span v-if="modelDecision.chart_analysis.answers[question.name]?.confidence != null">
                  · confidence
                  {{ modelDecision.chart_analysis.answers[question.name].confidence.toFixed(2) }}
                </span>
              </dd>
            </div>
          </dl>
          <p class="crossover-comparison">
            <strong>Visual claim:</strong>
            {{ modelDecision.chart_analysis.visual_crossover ?? 'unavailable' }} ·
            <strong>Python/SQLite:</strong>
            {{ modelDecision.chart_analysis.python_crossover ?? 'unavailable' }} ·
            <strong>Comparison:</strong>
            {{ modelDecision.chart_analysis.crossover_validation.replaceAll('_', ' ') }}
          </p>
          <p class="record-id">
            PNG SHA-256: {{ modelDecision.chart_analysis.image_sha256 ?? 'not saved' }}
          </p>
        </section>

      </section>

      </details>

      <section class="agents-activity-log" aria-labelledby="agents-activity-title">
        <header>
          <h2 id="agents-activity-title">Activity log</h2>
          <span>{{ agentActivityEntries.length }} event{{ agentActivityEntries.length === 1 ? '' : 's' }}</span>
        </header>
        <div class="agents-activity-rows">
          <article v-for="(entry, index) in agentActivityEntries" :key="entry.id">
            <span>{{ String(index + 1).padStart(2, '0') }}</span>
            <strong>{{ entry.role }}</strong>
            <p>{{ entry.message }}</p>
            <code v-if="entry.reference">{{ entry.reference }}</code>
          </article>
        </div>
        <footer>{{ automationActive ? 'Waiting for the next completed candle.' : 'Monitor stopped.' }}</footer>
      </section>

      </div>

      <div v-show="currentPage === 'chart'" class="chart-page">
      <section class="sma-controls" aria-labelledby="sma-controls-title">
        <div>
          <h2 id="sma-controls-title">Simple moving averages</h2>
          <p>
            Completed candles only · applied SMA({{ appliedShortWindow }}) / SMA({{
              appliedLongWindow
            }})
          </p>
        </div>
        <div class="sma-fields">
          <label>
            <span>Short window</span>
            <input
              v-model="shortWindowInput"
              aria-label="Short SMA window"
              type="number"
              min="1"
              step="1"
            />
          </label>
          <label>
            <span>Long window</span>
            <input
              v-model="longWindowInput"
              aria-label="Long SMA window"
              type="number"
              min="2"
              step="1"
            />
          </label>
          <button type="button" :disabled="Boolean(smaWindowError)" @click="applySmaWindows">
            Apply averages
          </button>
        </div>
        <p v-if="smaWindowError" class="sma-validation invalid" aria-live="polite">
          {{ smaWindowError }}
        </p>
      </section>

      <section class="indicator-controls" aria-labelledby="indicator-controls-title">
        <header>
          <div>
            <h2 id="indicator-controls-title">Configured chart indicators</h2>
          </div>
          <strong>{{ configuredIndicators.length }} saved</strong>
        </header>
        <div class="indicator-fields">
          <label>
            <span>Indicator type</span>
            <select v-model="indicatorTypeInput" aria-label="Indicator type">
              <option v-for="item in indicatorTypes" :key="item.type" :value="item.type">
                {{ item.label }}
              </option>
            </select>
          </label>
          <label>
            <span>Indicator name</span>
            <input
              v-model="indicatorNameInput"
              aria-label="Indicator name"
              type="text"
              placeholder="Range 2"
            />
          </label>
          <label>
            <span>Window</span>
            <input
              v-model="indicatorWindowInput"
              aria-label="Indicator window"
              type="number"
              step="1"
            />
          </label>
          <button type="button" :disabled="savingIndicator" @click="createChartIndicator">
            {{ savingIndicator ? 'Saving…' : 'Add indicator' }}
          </button>
        </div>
        <p v-if="indicatorFormError" class="indicator-feedback invalid" aria-live="polite">
          {{ indicatorFormError }} Existing valid indicators were kept.
        </p>
        <p v-else-if="indicatorFormMessage" class="indicator-feedback" aria-live="polite">
          {{ indicatorFormMessage }}
        </p>
        <div class="saved-indicators" aria-label="Saved chart indicators">
          <span v-if="configuredIndicators.length === 0">No named indicators saved for this chart.</span>
          <article v-for="item in configuredIndicators" :key="item.id">
            <div class="saved-indicator-heading">
              <strong>{{ item.name }}</strong>
              <button
                type="button"
                :aria-label="`Remove ${item.name}`"
                :disabled="removingIndicatorId !== null"
                @click="removeChartIndicator(item.id)"
              >
                {{ removingIndicatorId === item.id ? 'Removing…' : 'Remove' }}
              </button>
            </div>
            <span>{{ item.label ?? item.type }} · window {{ item.settings.window }}</span>
          </article>
        </div>
      </section>

      <section v-if="mode === 'replay'" class="replay-controls" aria-labelledby="replay-controls-title">
        <header>
          <div>
            <h2 id="replay-controls-title">Saved SQLite observations</h2>
          </div>
          <strong>{{ replayStatus }}</strong>
        </header>
        <div class="replay-fields">
          <label>
            <span>Saved symbol</span>
            <select v-model="symbol" aria-label="Replay symbol" @change="applyReplaySymbol">
              <option v-for="option in replayOptions" :key="option.symbol" :value="option.symbol">
                {{ option.symbol }} · {{ option.observation_count }} observations
              </option>
            </select>
          </label>
          <label>
            <span>Start UTC</span>
            <input v-model="replayStart" aria-label="Replay start UTC" type="text" />
          </label>
          <label>
            <span>End UTC</span>
            <input v-model="replayEnd" aria-label="Replay end UTC" type="text" />
          </label>
          <label>
            <span>Speed</span>
            <select v-model="replaySpeed" aria-label="Replay speed">
              <option value="1">1×</option>
              <option value="10">10×</option>
              <option value="25">25×</option>
              <option value="100">100×</option>
              <option value="1000">1000×</option>
            </select>
          </label>
          <button type="button" :disabled="replayOptions.length === 0" @click="startReplay">
            Start replay
          </button>
        </div>
        <div class="replay-progress" aria-live="polite">
          <span>{{ replayMessage || `${replayPosition}/${replayTotal} observations` }}</span>
          <span v-if="replayReceiptTime">Original receipt: {{ replayReceiptTime }}</span>
        </div>
      </section>

      <section class="chart-assistant-layout" aria-label="Chart snapshot and AI assistants">
        <div class="chart-snapshot-column">
          <header class="chart-workspace-heading">
            <div>
              <p class="eyebrow">{{ symbol }} · {{ timeframeLabel }} · {{ source }}</p>
              <h2>Chart snapshot</h2>
              <p>Freeze the selected chart for AI review.</p>
            </div>
            <button
              type="button"
              :disabled="chartAnalysisSubmitting || historyStatus !== 'ready'"
              @click="askAboutChart"
            >
              {{ chartAnalysisSubmitting ? 'Capturing and asking…' : 'Ask about chart' }}
            </button>
          </header>

          <p v-if="decisionError" class="decision-feedback invalid" aria-live="polite">
            {{ decisionError }}
          </p>
          <p v-else-if="decisionMessage" class="decision-feedback" aria-live="polite">
            {{ decisionMessage }}
          </p>

          <figure v-if="chartCapture" class="workstation-capture">
            <img
              :src="chartCapture.image_data_url"
              :alt="`Frozen ${chartCapture.context.symbol} ${chartCapture.context.timeframe} chart through ${chartCapture.context.cutoff}`"
            />
            <figcaption>
              <strong>Frozen chart evidence</strong>
              <span>
                {{ chartCapture.context.symbol }} · {{ chartCapture.context.timeframe }} · cutoff
                {{ chartCapture.context.cutoff }}
              </span>
              <span>
                {{ chartCapture.context.range_from }} through {{ chartCapture.context.range_to }} ·
                {{ chartCapture.context.candle_count }} candles
              </span>
            </figcaption>
          </figure>

          <MarketChart
            v-if="historyStatus === 'ready'"
            ref="marketChart"
            :candles="candles"
            :symbol="symbol"
            :timeframe="timeframeLabel"
            :timeframe-code="timeframe"
            :source="source"
            :mode="mode === 'replay' ? 'Replay' : 'Live'"
            :feed-status="feedStatus"
            :forming-timestamp="formingTimestamp"
            :coverage="coverage"
            :moving-averages="movingAverages"
            :short-window="appliedShortWindow"
            :long-window="appliedLongWindow"
            :configured-indicators="configuredIndicators"
            @remove-indicator="removeChartIndicator"
          />

          <section v-else class="loading-card" aria-live="polite">
            <strong v-if="historyStatus === 'loading'">Loading candle history…</strong>
            <template v-else>
              <strong>Historical data unavailable</strong>
              <span>{{ errorMessage }}</span>
            </template>
          </section>
        </div>

        <aside class="assistant-column" aria-label="Read-only workstation assistants">
        <section class="chat-panel" aria-labelledby="chat-title">
          <div class="chat-heading">
            <div>
              <h2 id="chat-title">Workstation text assistant</h2>
            </div>
            <button type="button" class="chat-reset" :disabled="chatBusy" @click="clearTypedChat">
              New chat
            </button>
          </div>
          <p class="chat-description">Ask about candles, signals, decisions, or the simulated account. Read-only.</p>
          <div v-if="chatTranscript.length" class="chat-transcript" aria-label="Typed chat transcript">
            <article
              v-for="(entry, index) in chatTranscript"
              :key="`${entry.role}-${index}`"
              :class="`chat-${entry.role}`"
            >
              <strong>{{ entry.role === 'user' ? 'You' : 'Assistant' }}</strong>
              <p>{{ entry.text }}</p>
              <small v-if="entry.provider">{{ entry.provider }}</small>
            </article>
          </div>
          <p v-else class="chat-empty">No messages yet.</p>
          <div class="chat-examples" aria-label="Typed assistant example questions">
            <button
              type="button"
              :disabled="chatBusy"
              @click="askTypedChatExample('What are the current SMA values and last confirmed crossover?')"
            >
              Explain the SMA signal
            </button>
            <button
              type="button"
              :disabled="chatBusy"
              @click="askTypedChatExample('Summarize the simulated account, fills, and profit or loss.')"
            >
              Summarize the paper account
            </button>
          </div>
          <label class="chat-composer">
            <span>Your question</span>
            <textarea
              v-model="chatQuestion"
              aria-label="Typed assistant question"
              rows="3"
              maxlength="1000"
              placeholder="Ask a question about this workstation…"
              @keydown.enter.exact.prevent="sendTypedChatQuestion"
            ></textarea>
          </label>
          <div class="chat-actions">
            <span>{{ chatQuestion.length }}/1000</span>
            <button
              type="button"
              :disabled="chatBusy || !chatQuestion.trim()"
              @click="sendTypedChatQuestion"
            >
              {{ chatBusy ? 'Answering…' : 'Send' }}
            </button>
          </div>
          <p v-if="chatError" class="decision-feedback invalid" aria-live="assertive">
            {{ chatError }}
          </p>
          <p v-else-if="chatBusy" class="chat-status" aria-live="polite">
            Reading the latest bounded workstation facts…
          </p>
        </section>

        <section class="voice-panel" aria-labelledby="voice-title">
          <div class="voice-heading">
            <div>
              <h2 id="voice-title">Chart voice assistant</h2>
            </div>
            <strong :class="voiceMicrophoneActive ? 'microphone-active' : 'microphone-inactive'">
              {{ voiceBadgeText }}
            </strong>
          </div>

          <p v-if="voiceLoading" class="voice-empty">Loading the selected decision…</p>
          <div v-else-if="voiceSummary" class="voice-record">
            <div class="voice-record-title">
              <div>
                <span class="decision-label">Selected decision</span>
                <h3>{{ voiceSummary.symbol ?? 'Unknown symbol' }} · {{ voiceSummary.timeframe ?? 'Unknown timeframe' }}</h3>
              </div>
              <span class="record-id">{{ voiceSummary.decision_id }}</span>
            </div>
            <dl class="voice-facts">
              <div>
                <dt>Agents</dt>
                <dd>
                  Analyst {{ voiceSummary.agents.analyst_proposal?.toUpperCase() ?? 'unavailable' }} ·
                  reviewer {{ voiceSummary.agents.reviewer_verdict?.replaceAll('_', ' ') ?? 'unavailable' }}
                </dd>
              </div>
              <div>
                <dt>Python final check</dt>
                <dd>{{ voiceSummary.agents.python_final_status?.replaceAll('_', ' ') ?? 'unavailable' }}</dd>
              </div>
              <div>
                <dt>Recorded paper outcome</dt>
                <dd>
                  {{ voiceSummary.paper_outcome.outcome?.replaceAll('_', ' ') ?? 'analysis only' }} ·
                  {{ voiceSummary.paper_outcome.reason }}
                </dd>
              </div>
              <div>
                <dt>Resulting paper account</dt>
                <dd v-if="voiceSummary.paper_outcome.resulting_account">
                  {{ voiceSummary.paper_outcome.resulting_account.cash_balance == null ? 'Unavailable' : formatMoney(voiceSummary.paper_outcome.resulting_account.cash_balance) }} cash ·
                  {{ voiceSummary.paper_outcome.resulting_account.position_quantity ?? '—' }} shares
                </dd>
                <dd v-else>No execution-linked account change is stored for this decision.</dd>
              </div>
            </dl>
          </div>
          <p v-else class="voice-empty">Select a saved chart decision to begin.</p>
          <p class="voice-privacy-note">
            <template v-if="voiceSummary">
              Microphone access begins only after you choose Start voice.
            </template>
            <template v-else>
              Voice requires a saved chart decision from a completed candle.
            </template>
          </p>

          <div class="voice-controls">
            <button
              type="button"
              :disabled="!voiceSummary || voiceLoading || voiceStarting || voiceMicrophoneActive"
              @click="startVoiceConversation"
            >
              {{ voiceStarting ? 'Starting voice…' : 'Start voice' }}
            </button>
            <button
              type="button"
              class="secondary"
              :disabled="!voiceMicrophoneActive"
              @click="endVoiceConversation"
            >
              End voice
            </button>
            <audio ref="voiceAudio" autoplay controls aria-label="OpenAI live incoming audio"></audio>
          </div>
          <p v-if="voiceError" class="decision-feedback invalid" aria-live="assertive">
            {{ voiceError }}
          </p>

          <div class="voice-prompts">
            <strong>Example questions</strong>
            <ol>
              <li>Ask “What did the agents decide for this symbol?”</li>
              <li>Then ask “What happened to the paper account?”</li>
            </ol>
          </div>
          <div v-if="voiceTranscript.length" class="voice-transcript" aria-label="Voice transcript">
            <p v-for="(entry, index) in voiceTranscript" :key="`${entry.role}-${index}`">
              <strong>{{ entry.role === 'user' ? 'You' : 'Assistant' }}:</strong>
              {{ entry.text }}
            </p>
          </div>
        </section>
        </aside>
      </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
:global(*) {
  box-sizing: border-box;
}

:global(body) {
  margin: 0;
  color: #15233a;
  background: #e9eef5;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont,
    "Segoe UI", sans-serif;
}

button {
  font: inherit;
}

.app-shell {
  min-height: 100vh;
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.9rem max(1rem, calc((100vw - 1180px) / 2));
  border-bottom: 1px solid #d3dce9;
  background: rgb(255 255 255 / 92%);
  backdrop-filter: blur(12px);
}

.brand,
.connection-group {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.brand-mark {
  display: grid;
  width: 2.35rem;
  height: 2.35rem;
  place-items: center;
  border-radius: 0.65rem;
  background: #173b73;
  color: #ffffff;
  font-size: 0.8rem;
  font-weight: 900;
}

.brand div {
  display: grid;
  gap: 0.15rem;
}

.brand div span {
  color: #60708a;
  font-size: 0.75rem;
}

.connection {
  display: flex;
  align-items: center;
  gap: 0.42rem;
  color: #4f607a;
  font-size: 0.78rem;
  font-weight: 800;
  text-transform: capitalize;
}

.connection i {
  width: 0.55rem;
  height: 0.55rem;
  border-radius: 50%;
  background: #e4a11b;
}

.connection-connected i {
  background: #16a36a;
}

.connection-unavailable i {
  background: #e64a5f;
}

.connection-group button {
  padding: 0.55rem 0.8rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.55rem;
  background: #ffffff;
  color: #243c60;
  font-size: 0.8rem;
  font-weight: 800;
  cursor: pointer;
}

.connection-group button:hover {
  border-color: #6681a8;
  background: #f4f7fb;
}

.mode-control {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  color: #60708a;
  font-size: 0.72rem;
  font-weight: 800;
  text-transform: uppercase;
}

.mode-control select {
  padding: 0.4rem 0.55rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #ffffff;
  color: #243c60;
  font: inherit;
}

main {
  width: min(1180px, calc(100% - 2rem));
  margin: 0 auto;
  padding: 2.3rem 0 3rem;
}

.workspace-tabs {
  display: flex;
  gap: 0.45rem;
  margin-bottom: 1.5rem;
  padding: 0.35rem;
  border: 1px solid #c7d4e4;
  border-radius: 0.8rem;
  background: rgb(255 255 255 / 78%);
  box-shadow: 0 0.5rem 1.5rem rgb(23 59 115 / 6%);
}

.workspace-tabs a {
  padding: 0.62rem 0.85rem;
  border-radius: 0.55rem;
  color: #52657e;
  font-size: 0.82rem;
  font-weight: 850;
  text-decoration: none;
}

.workspace-tabs a:hover {
  background: #edf3fa;
  color: #173b73;
}

.workspace-tabs a[aria-current="page"] {
  background: #0d6b63;
  color: #ffffff;
}

.agents-page-heading,
.backtest-page-heading {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 1.5rem;
  margin-bottom: 1.5rem;
}

.agents-page-heading p:last-child,
.backtest-page-heading p:last-child {
  max-width: 44rem;
  margin: 0.85rem 0 0;
  color: #586a84;
  line-height: 1.55;
}

.agents-page-heading > a {
  flex: 0 0 auto;
  color: #0d6b63;
  font-size: 0.82rem;
  font-weight: 900;
  text-decoration: none;
}

.agents-page,
.chart-page,
.backtest-page {
  display: flex;
  flex-direction: column;
}

.backtest-page {
  gap: 1.25rem;
}

.backtest-card {
  padding: 1.1rem;
  border: 1px solid #c7d4e4;
  border-radius: 0.9rem;
  background: #ffffff;
  box-shadow: 0 0.75rem 2rem rgb(23 59 115 / 8%);
}

.backtest-card header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
}

.backtest-card h2,
.backtest-card header p,
.backtest-card > .eyebrow {
  margin-top: 0;
}

.backtest-card h2 {
  margin-bottom: 0.35rem;
  color: #193556;
  font-size: 1.15rem;
}

.backtest-card header div > p:last-child {
  max-width: 50rem;
  margin-bottom: 0;
  color: #60708a;
  font-size: 0.8rem;
  line-height: 1.5;
}

.backtest-card header > strong {
  flex: 0 0 auto;
  color: #1f5a9c;
  font-size: 0.78rem;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.backtest-fields {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.75rem;
  align-items: end;
  margin-top: 1rem;
}

.backtest-fields label {
  display: grid;
  gap: 0.3rem;
  color: #687a94;
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
}

.backtest-fields input,
.backtest-fields select {
  min-width: 0;
  padding: 0.58rem 0.62rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #f8fafc;
  color: #203958;
  font: inherit;
  text-transform: none;
}

.backtest-fields button {
  min-height: 2.55rem;
  padding: 0.64rem 0.9rem;
  border: 0;
  border-radius: 0.55rem;
  background: #0d6b63;
  color: #ffffff;
  font-weight: 850;
  cursor: pointer;
}

.backtest-fields button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.backtest-validation {
  margin: 0.8rem 0 0;
  color: #24744f;
  font-size: 0.76rem;
}

.backtest-validation.invalid {
  color: #c0394b;
}

.backtest-summary {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.65rem;
  margin: 1rem 0 0;
}

.backtest-summary div {
  padding: 0.8rem;
  border: 1px solid #d7e0eb;
  border-radius: 0.65rem;
  background: #f7f9fc;
}

.backtest-summary dt,
.backtest-summary dd {
  margin: 0;
}

.backtest-summary dt {
  color: #72829a;
  font-size: 0.67rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.backtest-summary dd {
  margin-top: 0.3rem;
  color: #193556;
  font-size: 1rem;
  font-weight: 900;
}

.backtest-positive {
  color: #087f52 !important;
}

.backtest-negative {
  color: #c0394b !important;
}

.backtest-table {
  min-width: 58rem;
}

.backtest-table th,
.backtest-table td {
  padding: 0.58rem 0.65rem;
  border-bottom: 1px solid #dde4ed;
  color: #314966;
  font-size: 0.75rem;
  text-align: left;
  white-space: nowrap;
}

.backtest-table th {
  color: #60708a;
  font-size: 0.65rem;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.backtest-pending {
  margin: 0.85rem 0 0;
  padding: 0.75rem;
  border-left: 3px solid #d59c2f;
  background: #fff8e8;
  color: #795417;
}

.backtest-result-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.25rem;
}

.backtest-result-grid ul,
.backtest-result-grid p {
  color: #536681;
  font-size: 0.82rem;
  line-height: 1.55;
}

.backtest-result-grid ul {
  margin: 0.75rem 0 0;
  padding-left: 1.2rem;
}

.backtest-equity-log > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  color: #193556;
  cursor: pointer;
  list-style: none;
}

.backtest-equity-log > summary::-webkit-details-marker {
  display: none;
}

.backtest-equity-log > summary::after {
  content: 'Show history ▾';
  color: #0d6b63;
  font-size: 0.75rem;
  font-weight: 900;
}

.backtest-equity-log[open] > summary::after {
  content: 'Hide history ▴';
}

.backtest-equity-log > summary span {
  margin-left: auto;
  color: #72829a;
  font-size: 0.75rem;
}

.backtest-equity-log .order-table-wrap {
  margin-top: 1rem;
}

.agents-page .decision-panel {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
  order: 1;
}

.agents-page .paper-trading {
  order: 2;
}

.agents-page .decision-panel > header,
.agents-page .automation-panel,
.agents-page .decision-actions,
.agents-page .decision-panel > .decision-feedback,
.agents-page .chart-capture-preview,
.agents-page .decision-snapshot,
.agents-page .decision-result {
  grid-column: 1 / -1;
  margin-top: 0;
}

.agents-page .agent-review-result,
.agents-page .chart-analysis-result {
  min-width: 0;
  margin-top: 0;
}

.chart-assistant-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.85fr) minmax(19rem, 0.85fr);
  gap: 1.25rem;
  align-items: start;
  order: -1;
  margin-bottom: 1.5rem;
}

.chart-snapshot-column,
.chart-assistant-layout .chat-panel,
.chart-assistant-layout .voice-panel {
  min-width: 0;
  padding: 1rem;
  border: 1px solid #c7d4e4;
  border-radius: 0.9rem;
  background: #ffffff;
  box-shadow: 0 0.75rem 2rem rgb(23 59 115 / 8%);
}

.assistant-column {
  position: sticky;
  top: 1rem;
  display: grid;
  min-width: 0;
  gap: 1rem;
}

.chart-workspace-heading {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 0.9rem;
}

.chart-workspace-heading h2,
.chart-workspace-heading p {
  margin: 0;
}

.chart-workspace-heading h2 {
  color: #193556;
  font-size: 1.25rem;
}

.chart-workspace-heading div > p:last-child {
  margin-top: 0.35rem;
  color: #60708a;
  font-size: 0.78rem;
  line-height: 1.45;
}

.chart-workspace-heading button {
  flex: 0 0 auto;
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #0d6b63;
  color: #ffffff;
  font-weight: 850;
  cursor: pointer;
}

.chart-workspace-heading button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.chart-assistant-layout .voice-panel {
  position: static;
  margin-top: 0;
  border-color: #bca8d6;
  background: #faf7fd;
}

.chart-assistant-layout .chat-panel {
  border-color: #9fc9c4;
  background: #f4fbfa;
}

.chart-assistant-layout .chat-panel h2,
.chart-assistant-layout .voice-panel h2 {
  margin: 0.2rem 0 0;
  font-size: 1rem;
}

.chart-assistant-layout .chat-panel h2 {
  color: #155c56;
}

.chart-assistant-layout .voice-panel h2 {
  color: #3f285f;
}

.page-heading {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(26rem, 1fr);
  gap: 2rem;
  align-items: end;
  margin-bottom: 1.5rem;
}

.eyebrow {
  margin: 0 0 0.45rem;
  color: #1f5a9c;
  font-size: 0.75rem;
  font-weight: 900;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

h1 {
  margin: 0;
  color: #13233a;
  font-size: clamp(2rem, 4vw, 3.3rem);
  line-height: 1.02;
  letter-spacing: -0.045em;
}

.page-heading > div > p:last-child {
  max-width: 42rem;
  margin: 0.85rem 0 0;
  color: #586a84;
  line-height: 1.55;
}

.page-heading dl {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.65rem;
  margin: 0;
}

.page-heading dl div {
  padding: 0.75rem 0.9rem;
  border: 1px solid #d0d9e6;
  border-radius: 0.65rem;
  background: rgb(255 255 255 / 74%);
}

.page-heading dt,
.page-heading dd {
  margin: 0;
}

.sma-controls,
.indicator-controls,
.replay-controls,
.paper-trading,
.decision-panel {
  margin-bottom: 1.5rem;
  padding: 1rem 1.1rem;
  border: 1px solid #c7d4e4;
  border-radius: 0.9rem;
  background: #ffffff;
  box-shadow: 0 0.75rem 2rem rgb(23 59 115 / 8%);
}

.paper-trading header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
}

.paper-trading h2,
.paper-trading h3,
.paper-trading p {
  margin: 0;
}

.paper-trading h2 {
  color: #193556;
  font-size: 1.25rem;
}

.paper-trading header p:last-child {
  max-width: 52rem;
  margin-top: 0.35rem;
  color: #60708a;
  font-size: 0.8rem;
  line-height: 1.45;
}

.simulation-badge {
  flex: 0 0 auto;
  padding: 0.42rem 0.62rem;
  border-radius: 999px;
  background: #fff1d8;
  color: #8a5300;
  font-size: 0.7rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.paper-balances {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.7rem;
  margin: 1rem 0;
}

.paper-balances div {
  padding: 0.8rem;
  border: 1px solid #d0d9e6;
  border-radius: 0.65rem;
  background: #f6f9fc;
}

.paper-balances dt,
.paper-balances dd {
  margin: 0;
}

.paper-balances dt {
  color: #72829a;
  font-size: 0.68rem;
  font-weight: 900;
  letter-spacing: 0.07em;
  text-transform: uppercase;
}

.paper-balances dd {
  margin-top: 0.25rem;
  color: #173b73;
  font-size: 1.45rem;
  font-weight: 900;
}

.paper-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 0.55rem;
}

.paper-actions label {
  display: grid;
  gap: 0.3rem;
  color: #687a94;
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
}

.paper-actions input {
  width: 7rem;
  padding: 0.58rem 0.62rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #f8fafc;
  color: #203958;
  font: inherit;
}

.paper-actions button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.paper-actions button.secondary {
  border: 1px solid #9fb0c7;
  background: #ffffff;
  color: #29486f;
}

.paper-actions button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.paper-feedback {
  margin-top: 0.7rem !important;
  color: #24744f;
  font-size: 0.78rem;
}

.paper-feedback.invalid {
  color: #c0394b;
}

.decision-panel header,
.decision-card-heading,
.decision-result {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
}

.decision-panel h2,
.decision-panel h3,
.decision-panel p,
.decision-panel dl {
  margin: 0;
}

.decision-panel h2 {
  color: #193556;
  font-size: 1.25rem;
}

.decision-panel header p:last-child {
  max-width: 52rem;
  margin-top: 0.35rem;
  color: #60708a;
  font-size: 0.8rem;
  line-height: 1.45;
}

.automation-panel {
  margin-top: 1rem;
  padding: 0.9rem;
  border: 1px solid #b9cae0;
  border-radius: 0.75rem;
  background: #f2f7fd;
}

.automation-heading,
.automation-trace-title {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
}

.automation-heading h3 {
  margin-top: 0.2rem;
  color: #193556;
  font-size: 1rem;
}

.automation-on,
.automation-off,
.execution-filled,
.execution-no_order,
.execution-pending,
.execution-skipped {
  padding: 0.32rem 0.5rem;
  border-radius: 999px;
  background: #dff5eb;
  color: #087f52;
  font-size: 0.68rem;
  text-transform: uppercase;
}

.automation-off,
.execution-skipped {
  background: #fde8ec;
  color: #9b3343;
}

.execution-pending {
  background: #fff1d8;
  color: #8a5300;
}

.automation-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
  margin-top: 0.75rem;
}

.automation-controls button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.automation-controls button.secondary {
  border: 1px solid #9fb0c7;
  background: #ffffff;
  color: #29486f;
}

.automation-controls button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.automation-busy {
  color: #6e42a3;
  font-size: 0.75rem;
  font-weight: 800;
}

.automation-outcome-note {
  margin-top: 0.75rem !important;
  padding: 0.65rem 0.75rem;
  border-left: 3px solid #5c7698;
  border-radius: 0.4rem;
  background: #e7eef7;
  color: #52657e;
  font-size: 0.76rem;
  line-height: 1.45;
}

.automation-outcome-note strong {
  color: #29486f;
}

.automation-log {
  margin-top: 0.8rem;
  border: 1px solid #c7d4e4;
  border-radius: 0.65rem;
  background: #ffffff;
}

.automation-log > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.75rem;
  color: #193556;
  cursor: pointer;
  list-style: none;
}

.automation-log > summary::-webkit-details-marker {
  display: none;
}

.automation-log > summary span {
  display: flex;
  align-items: baseline;
  gap: 0.6rem;
}

.automation-log > summary small {
  color: #72829a;
  font-size: 0.7rem;
  font-weight: 700;
}

.automation-log > summary::after {
  content: "Show log ▾";
  color: #1f5a9c;
  font-size: 0.72rem;
  font-weight: 900;
}

.automation-log[open] > summary {
  border-bottom: 1px solid #d5e0ed;
}

.automation-log[open] > summary::after {
  content: "Hide log ▴";
}

.automation-log .automation-traces {
  margin-top: 0;
  padding: 0.75rem;
}

.automation-traces {
  display: grid;
  gap: 0.7rem;
  margin-top: 0.8rem;
}

.automation-traces > p {
  color: #60708a;
  font-size: 0.78rem;
}

.automation-traces article {
  padding: 0.75rem;
  border: 1px solid #d5e0ed;
  border-radius: 0.65rem;
  background: #ffffff;
}

.automation-trace-title > div {
  min-width: 0;
}

.automation-trace-title > div strong {
  display: block;
  overflow-wrap: anywhere;
  margin-top: 0.15rem;
  color: #193556;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.73rem;
}

.automation-traces ol {
  display: grid;
  gap: 0.35rem;
  margin: 0.7rem 0;
  padding-left: 1.25rem;
  color: #52657e;
  font-size: 0.75rem;
  line-height: 1.4;
}

.automation-traces li strong {
  color: #29486f;
}

.automation-traces article > p:last-child {
  color: #29486f;
  font-size: 0.76rem;
}

.voice-select-button {
  margin-top: 0.7rem;
  padding: 0.5rem 0.7rem;
  border: 1px solid #8c70b2;
  border-radius: 0.5rem;
  background: #ffffff;
  color: #6e42a3;
  font-weight: 800;
  cursor: pointer;
}

.decision-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.55rem;
  margin-top: 1rem;
}

.decision-actions button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.decision-actions button.secondary {
  border: 1px solid #9fb0c7;
  background: #ffffff;
  color: #29486f;
}

.decision-actions button.chart-question-button {
  background: #6e42a3;
}

.decision-actions button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.decision-feedback {
  margin-top: 0.7rem !important;
  color: #24744f;
  font-size: 0.78rem;
}

.decision-feedback.invalid {
  color: #c0394b;
}

.decision-snapshot,
.decision-result {
  margin-top: 1rem;
  padding: 0.9rem;
  border: 1px solid #d0d9e6;
  border-radius: 0.75rem;
  background: #f6f9fc;
}

.decision-card-heading h3,
.proposal-block h3,
.validation-block h3 {
  margin-top: 0.18rem;
  color: #193556;
  font-size: 1rem;
  text-transform: capitalize;
}

.decision-label {
  color: #1f5a9c;
  font-size: 0.66rem;
  font-weight: 900;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}

.eligibility-eligible,
.eligibility-ineligible {
  padding: 0.32rem 0.5rem;
  border-radius: 999px;
  color: #087f52;
  background: #dff5eb;
  font-size: 0.7rem;
  text-transform: uppercase;
}

.eligibility-ineligible {
  color: #9b3343;
  background: #fde8ec;
}

.record-id {
  overflow-wrap: anywhere;
  margin-top: 0.5rem !important;
  color: #7b8aa1;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 0.67rem;
}

.decision-facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.65rem;
  margin-top: 0.75rem !important;
}

.decision-facts div {
  padding: 0.6rem;
  border: 1px solid #dbe3ed;
  border-radius: 0.55rem;
  background: #ffffff;
}

.decision-facts dt {
  color: #72829a;
  font-size: 0.64rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.decision-facts dd {
  margin: 0.25rem 0 0;
  color: #203958;
  font-size: 0.76rem;
  font-weight: 700;
  line-height: 1.4;
}

.decision-result {
  display: grid;
  grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
}

.proposal-block,
.validation-block {
  min-width: 0;
}

.proposal-block p,
.validation-block p,
.decision-explanation {
  margin-top: 0.32rem !important;
  color: #60708a;
  font-size: 0.76rem;
  line-height: 1.45;
}

.decision-explanation,
.decision-result > .record-id {
  grid-column: 1 / -1;
}

.decision-result > .voice-select-button {
  grid-column: 1 / -1;
  justify-self: start;
}

.voice-panel {
  margin-top: 1rem;
  padding: 0.95rem;
  border: 1px solid #bca8d6;
  border-radius: 0.75rem;
  background: #faf7fd;
}

.chat-heading {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 0.75rem;
}

.chat-reset {
  flex: 0 0 auto;
  padding: 0.45rem 0.6rem;
  border: 1px solid #78aaa4;
  border-radius: 0.45rem;
  background: #ffffff;
  color: #155c56;
  font-size: 0.72rem;
  font-weight: 800;
  cursor: pointer;
}

.chat-description,
.chat-empty,
.chat-status,
.chat-grounding {
  margin: 0.65rem 0 0;
  color: #516f6c;
  font-size: 0.75rem;
  line-height: 1.45;
}

.chat-transcript {
  display: grid;
  max-height: 18rem;
  gap: 0.55rem;
  margin-top: 0.75rem;
  overflow-y: auto;
}

.chat-transcript article {
  padding: 0.65rem;
  border: 1px solid #c9dfdc;
  border-radius: 0.55rem;
  background: #ffffff;
  color: #294743;
  font-size: 0.76rem;
  line-height: 1.45;
}

.chat-transcript article.chat-user {
  margin-left: 1.25rem;
  border-color: #a8c8e6;
  background: #f3f8fd;
  color: #274b70;
}

.chat-transcript p {
  margin: 0.2rem 0 0;
  white-space: pre-wrap;
}

.chat-transcript small {
  display: block;
  margin-top: 0.35rem;
  color: #718681;
}

.chat-examples {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-top: 0.75rem;
}

.chat-examples button {
  padding: 0.4rem 0.55rem;
  border: 1px solid #b7d5d1;
  border-radius: 999px;
  background: #e7f4f2;
  color: #155c56;
  font-size: 0.68rem;
  font-weight: 750;
  cursor: pointer;
}

.chat-composer {
  display: grid;
  gap: 0.35rem;
  margin-top: 0.75rem;
  color: #345d58;
  font-size: 0.7rem;
  font-weight: 850;
}

.chat-composer textarea {
  width: 100%;
  min-height: 5.2rem;
  padding: 0.6rem;
  resize: vertical;
  border: 1px solid #a9c9c5;
  border-radius: 0.5rem;
  background: #ffffff;
  color: #1f3d3a;
  font: inherit;
  font-weight: 500;
  line-height: 1.45;
}

.chat-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin-top: 0.45rem;
  color: #718681;
  font-size: 0.68rem;
}

.chat-actions button {
  padding: 0.55rem 0.8rem;
  border: 0;
  border-radius: 0.5rem;
  background: #0d6b63;
  color: #ffffff;
  font-weight: 850;
  cursor: pointer;
}

.chat-actions button:disabled,
.chat-examples button:disabled,
.chat-reset:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.chat-grounding {
  padding-top: 0.55rem;
  border-top: 1px solid #c9dfdc;
}

.voice-heading,
.voice-record-title {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
}

.voice-heading h3,
.voice-record-title h3 {
  margin-top: 0.2rem;
  color: #3f285f;
  font-size: 1rem;
}

.microphone-active,
.microphone-inactive {
  flex: 0 0 auto;
  padding: 0.35rem 0.55rem;
  border-radius: 999px;
  background: #dff5eb;
  color: #087f52;
  font-size: 0.68rem;
  text-transform: uppercase;
}

.microphone-inactive {
  background: #edf0f4;
  color: #687a94;
}

.voice-record {
  margin-top: 0.8rem;
  padding: 0.8rem;
  border: 1px solid #d8cce6;
  border-radius: 0.65rem;
  background: #ffffff;
}

.voice-record-title .record-id {
  max-width: 45%;
  margin-top: 0 !important;
  text-align: right;
}

.voice-facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.55rem;
  margin-top: 0.7rem !important;
}

.voice-facts div {
  padding: 0.6rem;
  border-radius: 0.5rem;
  background: #f7f3fb;
}

.voice-facts dt {
  color: #7d6598;
  font-size: 0.64rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.voice-facts dd {
  margin: 0.25rem 0 0;
  color: #423354;
  font-size: 0.75rem;
  line-height: 1.45;
}

.voice-empty,
.voice-status {
  margin-top: 0.7rem !important;
  color: #675879;
  font-size: 0.78rem;
}

.voice-privacy-note {
  margin-top: 0.55rem !important;
  padding: 0.6rem 0.7rem;
  border-left: 3px solid #9f8db6;
  border-radius: 0.35rem;
  background: #f2ecf8;
  color: #675879;
  font-size: 0.74rem;
  line-height: 1.45;
}

.voice-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
  margin-top: 0.8rem;
}

.voice-controls button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #6e42a3;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.voice-controls button.secondary {
  border: 1px solid #9f8db6;
  background: #ffffff;
  color: #5d447a;
}

.voice-controls button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.voice-controls audio {
  min-width: 15rem;
  max-width: 100%;
  height: 2.3rem;
}

.voice-prompts,
.voice-transcript {
  margin-top: 0.75rem;
  padding: 0.7rem;
  border-radius: 0.55rem;
  background: #eee7f6;
  color: #514060;
  font-size: 0.75rem;
  line-height: 1.5;
}

.voice-prompts ol {
  margin: 0.35rem 0 0;
  padding-left: 1.25rem;
}

.voice-transcript {
  display: grid;
  gap: 0.35rem;
  background: #ffffff;
  border: 1px solid #ded5e8;
}

.chart-capture-preview,
.workstation-capture,
.chart-analysis-result,
.agent-review-result {
  margin: 1rem 0 0;
  padding: 0.9rem;
  border: 1px solid #d0d9e6;
  border-radius: 0.75rem;
  background: #f6f9fc;
}

.agent-role-grid,
.review-checks {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.65rem;
  margin-top: 0.75rem;
}

.agent-role-grid article,
.review-checks div {
  padding: 0.7rem;
  border: 1px solid #dbe3ed;
  border-radius: 0.55rem;
  background: #ffffff;
}

.agent-role-grid h3 {
  margin-top: 0.25rem;
  color: #193556;
  font-size: 1rem;
  text-transform: capitalize;
}

.agent-role-grid p,
.review-final-detail {
  margin: 0.35rem 0 0 !important;
  color: #60708a;
  font-size: 0.74rem;
  line-height: 1.45;
}

.review-checks dt {
  color: #72829a;
  font-size: 0.65rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.review-checks dd {
  margin: 0.3rem 0 0;
  color: #203958;
  font-size: 0.74rem;
  line-height: 1.45;
}

.chart-capture-preview img,
.workstation-capture img {
  display: block;
  width: 100%;
  border: 1px solid #26364f;
  border-radius: 0.55rem;
  background: #0d1627;
}

.chart-capture-preview figcaption,
.workstation-capture figcaption {
  display: grid;
  gap: 0.2rem;
  margin-top: 0.65rem;
  color: #60708a;
  font-size: 0.73rem;
}

.chart-capture-preview figcaption strong,
.workstation-capture figcaption strong {
  color: #193556;
}

.chart-question-list {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.65rem;
  margin: 0.75rem 0 0;
}

.chart-question-list div {
  padding: 0.65rem;
  border: 1px solid #dbe3ed;
  border-radius: 0.55rem;
  background: #ffffff;
}

.chart-question-list dt {
  color: #60708a;
  font-size: 0.7rem;
  line-height: 1.4;
}

.chart-question-list dd {
  margin: 0.35rem 0 0;
  color: #193556;
  font-size: 0.82rem;
  font-weight: 900;
  text-transform: capitalize;
}

.chart-question-list dd span {
  color: #72829a;
  font-size: 0.7rem;
  font-weight: 700;
}

.crossover-comparison {
  margin-top: 0.75rem !important;
  color: #405675;
  font-size: 0.76rem;
}

.order-history,
.pnl-history {
  margin-top: 1rem;
  padding-top: 0.9rem;
  border-top: 1px solid #dde4ed;
}

.order-history h3,
.pnl-history h3 {
  color: #193556;
  font-size: 0.95rem;
}

.order-history > p,
.pnl-history p {
  margin-top: 0.55rem;
  color: #60708a;
  font-size: 0.78rem;
}

.order-table-wrap {
  overflow-x: auto;
  margin-top: 0.6rem;
}

.order-history table,
.pnl-history table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.76rem;
  text-align: left;
}

.order-history th,
.order-history td,
.pnl-history th,
.pnl-history td {
  padding: 0.58rem 0.5rem;
  border-bottom: 1px solid #e2e8f0;
  vertical-align: top;
}

.order-history th,
.pnl-history th {
  color: #72829a;
  font-size: 0.65rem;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.order-history td small {
  display: block;
  max-width: 19rem;
  margin-top: 0.15rem;
  color: #9b3343;
}

.pnl-history > div:first-child {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.5rem;
}

.pnl-history td:nth-last-child(-n + 3) {
  font-variant-numeric: tabular-nums;
  font-weight: 800;
}

.order-filled {
  color: #087f52;
}

.order-pending {
  color: #975d00;
}

.order-rejected {
  color: #c0394b;
}

.indicator-controls header,
.indicator-controls .saved-indicators {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.indicator-controls h2,
.indicator-controls p {
  margin: 0;
}

.indicator-controls h2 {
  color: #193556;
  font-size: 1.1rem;
}

.indicator-controls header p:last-child {
  max-width: 48rem;
  margin-top: 0.3rem;
  color: #60708a;
  font-size: 0.76rem;
}

.indicator-controls header > strong {
  color: #1f5a9c;
}

.indicator-fields {
  display: grid;
  grid-template-columns: 1.25fr 1.25fr 0.6fr auto;
  gap: 0.7rem;
  align-items: end;
  margin-top: 0.9rem;
}

.indicator-fields label {
  display: grid;
  gap: 0.3rem;
  color: #687a94;
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
}

.indicator-fields input,
.indicator-fields select {
  min-width: 0;
  padding: 0.58rem 0.62rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #f8fafc;
  color: #203958;
  font: inherit;
  text-transform: none;
}

.indicator-fields button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.indicator-fields button:disabled {
  cursor: wait;
  opacity: 0.55;
}

.indicator-feedback {
  margin-top: 0.7rem !important;
  color: #24744f;
  font-size: 0.76rem;
}

.indicator-feedback.invalid {
  color: #c0394b;
}

.saved-indicators {
  justify-content: flex-start !important;
  margin-top: 0.8rem;
  color: #60708a;
  font-size: 0.76rem;
}

.saved-indicators article {
  display: grid;
  gap: 0.12rem;
  min-width: 9rem;
  padding: 0.55rem 0.7rem;
  border: 1px solid #d0d9e6;
  border-radius: 0.55rem;
  background: #f6f9fc;
}

.saved-indicators article strong {
  color: #193556;
}

.saved-indicator-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.7rem;
}

.saved-indicator-heading button {
  padding: 0.25rem 0.45rem;
  border: 1px solid #c6d1df;
  border-radius: 0.4rem;
  background: #ffffff;
  color: #a12f42;
  font: inherit;
  font-size: 0.68rem;
  font-weight: 800;
  cursor: pointer;
}

.saved-indicator-heading button:hover,
.saved-indicator-heading button:focus-visible {
  border-color: #c0394b;
  background: #fff4f6;
  outline: none;
}

.saved-indicator-heading button:disabled {
  cursor: wait;
  opacity: 0.5;
}

.sma-controls {
  display: grid;
  grid-template-columns: minmax(15rem, 1fr) auto;
  gap: 0.75rem 1.25rem;
  align-items: end;
}

.sma-controls h2,
.sma-controls p {
  margin: 0;
}

.sma-controls h2 {
  color: #193556;
  font-size: 1.1rem;
}

.sma-controls > div > p:last-child {
  margin-top: 0.3rem;
  color: #60708a;
  font-size: 0.78rem;
}

.sma-fields {
  display: flex;
  align-items: end;
  gap: 0.65rem;
}

.sma-fields label {
  display: grid;
  gap: 0.3rem;
  color: #687a94;
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
}

.sma-fields input {
  width: 7rem;
  padding: 0.58rem 0.62rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #f8fafc;
  color: #203958;
  font: inherit;
}

.sma-fields button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.sma-fields button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.sma-validation {
  grid-column: 1 / -1;
  color: #24744f;
  font-size: 0.76rem;
}

.sma-validation.invalid {
  color: #c0394b;
}

.replay-controls header,
.replay-progress {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.replay-controls h2 {
  margin: 0;
  color: #193556;
  font-size: 1.1rem;
}

.replay-controls header > strong {
  color: #1f5a9c;
  text-transform: capitalize;
}

.replay-fields {
  display: grid;
  grid-template-columns: 1.3fr 1.5fr 1.5fr 0.7fr auto;
  gap: 0.7rem;
  align-items: end;
  margin-top: 0.9rem;
}

.replay-fields label {
  display: grid;
  gap: 0.3rem;
  color: #687a94;
  font-size: 0.7rem;
  font-weight: 800;
  text-transform: uppercase;
}

.replay-fields input,
.replay-fields select {
  min-width: 0;
  padding: 0.58rem 0.62rem;
  border: 1px solid #bdc9d9;
  border-radius: 0.5rem;
  background: #f8fafc;
  color: #203958;
  font: inherit;
  text-transform: none;
}

.replay-fields button {
  padding: 0.64rem 0.85rem;
  border: 0;
  border-radius: 0.55rem;
  background: #173b73;
  color: #ffffff;
  font-weight: 800;
  cursor: pointer;
}

.replay-fields button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.replay-progress {
  margin-top: 0.8rem;
  color: #60708a;
  font-size: 0.78rem;
}

.page-heading select {
  width: 100%;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.status-value {
  text-transform: capitalize;
}

.feed-live,
.feed-connected-—-awaiting-update {
  color: #087f52;
}

.feed-disconnected,
.feed-unavailable {
  color: #c0394b;
}

.feed-recorded-replay {
  color: #975d00;
}

.page-heading dt {
  color: #72829a;
  font-size: 0.67rem;
  font-weight: 900;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.page-heading dd {
  margin-top: 0.25rem;
  color: #203958;
  font-size: 0.85rem;
  font-weight: 800;
}

.loading-card {
  display: grid;
  min-height: 28rem;
  place-content: center;
  gap: 0.5rem;
  border: 1px solid #ced8e5;
  border-radius: 1rem;
  background: #ffffff;
  color: #51627d;
  text-align: center;
}

@media (max-width: 850px) {
  .page-heading {
    grid-template-columns: 1fr;
  }

  .agents-page-heading {
    align-items: start;
    flex-direction: column;
  }

  .backtest-page-heading {
    align-items: start;
    flex-direction: column;
  }

  .agents-page .decision-panel,
  .chart-assistant-layout {
    grid-template-columns: 1fr;
  }

  .agents-page .agent-review-result,
  .agents-page .chart-analysis-result {
    grid-column: 1;
  }

  .assistant-column {
    position: static;
  }

  .connection {
    display: none;
  }

  .replay-fields {
    grid-template-columns: 1fr 1fr;
  }

  .backtest-fields,
  .backtest-summary,
  .backtest-result-grid {
    grid-template-columns: 1fr 1fr;
  }

  .indicator-fields {
    grid-template-columns: 1fr 1fr;
  }

  .paper-balances {
    grid-template-columns: 1fr;
  }

  .decision-facts,
  .decision-result,
  .chart-question-list,
  .agent-role-grid,
  .review-checks,
  .voice-facts {
    grid-template-columns: 1fr;
  }

  .decision-explanation,
  .decision-result > .record-id {
    grid-column: 1;
  }

  .voice-heading,
  .voice-record-title {
    align-items: stretch;
    flex-direction: column;
  }

  .voice-record-title .record-id {
    max-width: none;
    text-align: left;
  }

  .sma-controls {
    grid-template-columns: 1fr;
  }

  .sma-validation {
    grid-column: 1;
  }
}

@media (max-width: 560px) {
  .brand div span {
    display: none;
  }

  .connection-group button {
    padding-inline: 0.65rem;
  }

  main {
    width: min(100% - 1rem, 1180px);
    padding-top: 1.4rem;
  }

  .workspace-tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .workspace-tabs a {
    text-align: center;
  }

  .chart-workspace-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .sma-fields {
    align-items: stretch;
    flex-direction: column;
  }

  .sma-fields input {
    width: 100%;
  }

  .indicator-fields {
    grid-template-columns: 1fr;
  }
}

/* Ivory, baby-blue, and navy workstation theme. */
:global(:root) {
  --ivory: #fffaf0;
  --ivory-card: #fffdf6;
  --baby-blue: #edf7fc;
  --baby-blue-strong: #dceff8;
  --baby-blue-border: #c8dfeb;
  --navy: #17324d;
  --navy-soft: #2f5675;
  --muted-blue: #61788c;
  --theme-shadow: 0 0.7rem 1.8rem rgb(23 50 77 / 7%);
}

:global(html),
:global(body),
:global(button),
:global(input),
:global(select),
:global(textarea) {
  font-family: Roboto, Arial, Helvetica, sans-serif;
}

:global(body) {
  color: var(--navy);
  background: var(--ivory);
}

:global(button),
:global(input),
:global(select),
:global(textarea) {
  color: var(--navy);
}

.topbar {
  border-color: var(--baby-blue-border);
  background: rgb(255 250 240 / 94%);
}

.brand-mark,
.workspace-tabs a[aria-current='page'],
.chart-workspace-heading button,
.paper-actions button:not(.secondary),
.decision-form button,
.automation-controls button:not(.secondary),
.chart-question-actions button,
.sma-fields button,
.indicator-fields button,
.replay-fields button,
.chat-actions button,
.voice-controls button:not(.secondary),
.backtest-fields button {
  background: var(--navy);
  color: var(--ivory-card);
}

.brand div span,
.page-heading > div > p:last-child,
.agents-page-heading p:last-child,
.backtest-page-heading p:last-child,
.chart-workspace-heading div > p:last-child,
.chat-description,
.chat-empty,
.voice-empty,
.voice-status,
.backtest-card > p,
.backtest-card li {
  color: var(--muted-blue);
}

.connection-group button,
.mode-control select,
.workspace-tabs,
.simulation-badge,
.secondary,
.chat-reset,
.chat-examples button,
.saved-indicator-heading button {
  border-color: var(--baby-blue-border);
  background: var(--baby-blue);
  color: var(--navy);
}

.connection-group button:hover,
.workspace-tabs a:hover,
.secondary:hover,
.chat-reset:hover,
.chat-examples button:hover,
.saved-indicator-heading button:hover {
  border-color: #9fc5d9;
  background: var(--baby-blue-strong);
  color: var(--navy);
}

.workspace-tabs {
  background: var(--ivory-card);
  box-shadow: none;
}

.workspace-tabs a,
.agents-page-heading > a,
.eyebrow,
.decision-label {
  color: var(--navy-soft);
}

h1,
h2,
h3,
.paper-trading h2,
.decision-panel h2,
.chart-workspace-heading h2,
.chart-assistant-layout .chat-panel h2,
.chart-assistant-layout .voice-panel h2,
.sma-controls h2,
.indicator-controls h2,
.replay-controls h2 {
  color: var(--navy);
}

.backtest-card,
.chart-snapshot-column,
.chart-assistant-layout .chat-panel,
.chart-assistant-layout .voice-panel,
.sma-controls,
.indicator-controls,
.replay-controls,
.paper-trading,
.decision-panel,
.automation-panel,
.agent-review-result,
.chart-analysis-result {
  border-color: var(--baby-blue-border);
  background: var(--ivory-card);
  box-shadow: var(--theme-shadow);
}

.chart-assistant-layout .chat-panel,
.chart-assistant-layout .voice-panel,
.automation-panel,
.decision-snapshot,
.voice-record,
.voice-privacy-note,
.voice-prompts,
.chat-examples,
.chat-user,
.chat-assistant,
.automation-outcome-note {
  border-color: var(--baby-blue-border);
  background: var(--baby-blue);
}

.status-grid div,
.paper-balances div,
.backtest-summary div,
.decision-facts div,
.decision-result div,
.agent-role-grid article,
.review-checks article,
.voice-facts div,
.saved-indicators article,
.chart-question-list article {
  border-color: var(--baby-blue-border);
  background: var(--baby-blue);
}

.page-heading select,
.paper-actions input,
.decision-form input,
.decision-form select,
.backtest-fields input,
.backtest-fields select,
.sma-fields input,
.indicator-fields input,
.indicator-fields select,
.replay-fields input,
.replay-fields select,
.chat-composer textarea {
  border-color: var(--baby-blue-border);
  background: var(--ivory-card);
  color: var(--navy);
}

.paper-balances dd,
.status-grid dd,
.backtest-summary dd,
.saved-indicators strong,
.voice-facts dd,
.order-history h3 {
  color: var(--navy);
}

.simulation-badge,
.automation-on,
.microphone-inactive,
.microphone-active {
  background: var(--baby-blue-strong);
  color: var(--navy);
}

.order-table-wrap,
.automation-log,
.backtest-equity-log,
.workstation-capture,
table,
th,
td {
  border-color: var(--baby-blue-border);
}

thead,
th {
  background: var(--baby-blue);
  color: var(--navy-soft);
}

tbody tr:nth-child(even) {
  background: rgb(237 247 252 / 52%);
}

a,
.configured-inspector span {
  color: var(--navy-soft);
}

.record-id,
code {
  color: var(--navy-soft);
}

.decision-actions button.chart-question-button {
  background: var(--navy);
  color: var(--ivory-card);
}

.voice-select-button {
  border-color: var(--baby-blue-border);
  background: var(--baby-blue);
  color: var(--navy);
}

.automation-busy,
.voice-heading h3,
.voice-record-title h3,
.voice-facts dt,
.voice-facts dd,
.voice-empty,
.voice-status,
.voice-privacy-note,
.voice-prompts,
.chat-description,
.chat-empty,
.chat-status,
.chat-grounding,
.chat-composer,
.chat-actions {
  color: var(--navy-soft);
}

.voice-privacy-note,
.chat-grounding {
  border-color: var(--baby-blue-border);
}

/* Compact watchlist-agents dashboard. */
.agents-page {
  gap: 1rem;
}

.agents-monitor-card,
.scanner-watchlist,
.agents-chart-assessment,
.agents-activity-log,
.agents-records {
  border: 1px solid var(--baby-blue-border);
  border-radius: 0.9rem;
  background: var(--ivory-card);
  box-shadow: var(--theme-shadow);
}

.agents-monitor-card {
  padding: 1rem 1.1rem;
}

.agents-monitor-heading,
.scanner-watchlist > header,
.agents-chart-assessment > header,
.agents-activity-log > header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.agents-monitor-heading h2,
.agents-monitor-heading p,
.scanner-watchlist h2,
.agents-chart-assessment h2,
.agents-activity-log h2 {
  margin: 0;
}

.agents-monitor-heading h2,
.scanner-watchlist h2,
.agents-chart-assessment h2,
.agents-activity-log h2 {
  font-size: 1rem;
}

.agents-monitor-heading p {
  margin-top: 0.2rem;
  color: var(--muted-blue);
  font-size: 0.76rem;
}

.agents-monitor-controls {
  display: flex;
  flex-wrap: wrap;
  gap: 1.25rem;
  margin-top: 0.85rem;
}

.agents-monitor-controls fieldset {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 0.45rem;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.agents-monitor-controls legend,
.agents-monitor-controls label span {
  color: var(--navy-soft);
  font-size: 0.66rem;
  font-weight: 900;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.agents-monitor-controls legend {
  margin-bottom: 0.35rem;
}

.agents-monitor-controls label {
  display: grid;
  gap: 0.25rem;
}

.agents-monitor-controls input {
  width: 5.5rem;
  padding: 0.55rem 0.6rem;
  border: 1px solid var(--baby-blue-border);
  border-radius: 0.5rem;
  background: var(--ivory-card);
}

.agents-monitor-controls button,
.assessment-voice-button {
  padding: 0.58rem 0.75rem;
  border: 1px solid var(--navy);
  border-radius: 0.5rem;
  background: var(--navy);
  color: var(--ivory-card);
  font-weight: 800;
  cursor: pointer;
}

.agents-monitor-controls button.secondary {
  border-color: var(--baby-blue-border);
  background: var(--baby-blue);
  color: var(--navy);
}

.agents-monitor-controls button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.agents-account-strip {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 0;
}

.agents-account-strip dd {
  font-size: 1rem;
}

.agents-run-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  min-height: 1.5rem;
  color: var(--muted-blue);
  font-size: 0.75rem;
}

.agents-run-status span + span {
  padding-left: 0.75rem;
  border-left: 1px solid var(--baby-blue-border);
}

.agents-overview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  gap: 1rem;
  align-items: start;
}

.scanner-watchlist,
.agents-chart-assessment {
  min-width: 0;
  overflow: hidden;
}

.scanner-watchlist > header,
.agents-chart-assessment > header,
.agents-activity-log > header {
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--baby-blue-border);
}

.scanner-watchlist > header span,
.agents-activity-log > header span {
  color: var(--muted-blue);
  font-size: 0.72rem;
  font-weight: 700;
}

.scanner-table-wrap {
  overflow-x: auto;
}

.scanner-watchlist table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.8rem;
}

.scanner-watchlist th,
.scanner-watchlist td {
  padding: 0.7rem 0.9rem;
  border: 0;
  border-bottom: 1px solid var(--baby-blue-border);
  text-align: right;
  white-space: nowrap;
}

.scanner-watchlist th:first-child,
.scanner-watchlist td:first-child,
.scanner-watchlist th:last-child,
.scanner-watchlist td:last-child {
  text-align: left;
}

.scanner-watchlist th {
  background: var(--ivory-card);
  font-size: 0.68rem;
  text-transform: none;
}

.scanner-watchlist td:first-child {
  border-left: 3px solid var(--navy-soft);
}

.scanner-watchlist td strong,
.scanner-watchlist td small {
  display: block;
}

.scanner-watchlist td small {
  margin-top: 0.1rem;
  color: var(--muted-blue);
  font-size: 0.67rem;
}

.scanner-selected-row {
  background: var(--baby-blue);
}

.scanner-positive {
  color: #17715a;
}

.scanner-negative {
  color: #b13c50;
}

.scanner-state {
  display: inline-flex;
  padding: 0.25rem 0.45rem;
  border-radius: 999px;
  background: var(--baby-blue-strong);
  color: var(--navy);
  font-size: 0.66rem;
  font-weight: 800;
}

.scanner-watchlist > footer,
.agents-activity-log > footer {
  padding: 0.7rem 1rem;
  color: var(--muted-blue);
  font-size: 0.72rem;
}

.agents-chart-assessment > header > strong {
  color: var(--navy);
  font-size: 0.78rem;
}

.assessment-summary {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.85rem 1rem 0;
}

.assessment-summary h3,
.assessment-summary p {
  margin: 0;
}

.assessment-summary h3 {
  font-size: 1rem;
}

.assessment-summary h3 span,
.assessment-summary > span,
.assessment-summary p,
.assessment-empty {
  color: var(--muted-blue);
  font-size: 0.72rem;
}

.assessment-summary p {
  margin-top: 0.25rem;
}

.assessment-empty {
  margin: 0;
  padding: 1rem;
}

.assessment-chart {
  margin: 0.8rem 1rem 0;
  overflow: hidden;
  border: 1px solid var(--baby-blue-border);
  border-radius: 0.55rem;
  background: var(--ivory);
}

.assessment-chart img {
  display: block;
  width: 100%;
  max-height: 19rem;
  object-fit: contain;
}

.assessment-chart figcaption {
  padding: 0.45rem 0.6rem;
  border-top: 1px solid var(--baby-blue-border);
  color: var(--muted-blue);
  font-size: 0.68rem;
}

.assessment-facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.45rem;
  margin: 0.75rem 1rem;
}

.assessment-facts div {
  min-width: 0;
  padding: 0.55rem;
  border: 1px solid var(--baby-blue-border);
  border-radius: 0.45rem;
  background: var(--baby-blue);
}

.assessment-facts dt,
.assessment-facts dd {
  margin: 0;
}

.assessment-facts dt {
  color: var(--muted-blue);
  font-size: 0.61rem;
  font-weight: 900;
  text-transform: uppercase;
}

.assessment-facts dd {
  margin-top: 0.2rem;
  overflow-wrap: anywhere;
  font-size: 0.72rem;
}

.assessment-voice-button {
  margin: 0 1rem 1rem;
}

.agents-records {
  box-shadow: none;
}

.agents-records > summary {
  padding: 0.75rem 1rem;
  color: var(--navy-soft);
  font-size: 0.75rem;
  font-weight: 800;
  cursor: pointer;
}

.agents-records[open] > summary {
  border-bottom: 1px solid var(--baby-blue-border);
}

.agents-records .paper-trading,
.agents-records .decision-panel {
  margin: 1rem;
  box-shadow: none;
}

.agents-activity-log {
  overflow: hidden;
}

.agents-activity-rows article {
  display: grid;
  grid-template-columns: 2rem 6.5rem minmax(0, 1fr) minmax(0, auto);
  gap: 0.65rem;
  align-items: baseline;
  padding: 0.58rem 1rem;
  border-bottom: 1px solid var(--baby-blue-border);
  font-size: 0.72rem;
}

.agents-activity-rows article > span {
  color: var(--muted-blue);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.agents-activity-rows article > strong {
  color: var(--navy);
}

.agents-activity-rows article p {
  margin: 0;
  color: var(--navy-soft);
}

.agents-activity-rows article code {
  max-width: 18rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 0.65rem;
}

@media (max-width: 820px) {
  .agents-overview-grid {
    grid-template-columns: 1fr;
  }

  .agents-account-strip,
  .assessment-facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .agents-activity-rows article {
    grid-template-columns: 2rem 5.5rem minmax(0, 1fr);
  }

  .agents-activity-rows article code {
    grid-column: 3;
  }
}

@media (max-width: 560px) {
  .agents-monitor-controls,
  .agents-monitor-controls fieldset {
    align-items: stretch;
    flex-direction: column;
  }

  .agents-monitor-controls input {
    width: 100%;
  }

  .agents-account-strip,
  .assessment-facts {
    grid-template-columns: 1fr 1fr;
  }

  .agents-activity-rows article {
    grid-template-columns: 2rem minmax(0, 1fr);
  }

  .agents-activity-rows article p,
  .agents-activity-rows article code {
    grid-column: 2;
  }
}
</style>

