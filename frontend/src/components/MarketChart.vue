<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineStyle,
  LineSeries,
  createChart,
  createSeriesMarkers,
} from 'lightweight-charts'

const props = defineProps({
  candles: {
    type: Array,
    required: true,
  },
  symbol: {
    type: String,
    required: true,
  },
  timeframe: {
    type: String,
    required: true,
  },
  timeframeCode: {
    type: String,
    required: true,
  },
  source: {
    type: String,
    required: true,
  },
  mode: {
    type: String,
    required: true,
  },
  feedStatus: {
    type: String,
    default: 'idle',
  },
  formingTimestamp: {
    type: String,
    default: null,
  },
  coverage: {
    type: Object,
    default: null,
  },
  movingAverages: {
    type: Object,
    required: true,
  },
  shortWindow: {
    type: Number,
    required: true,
  },
  longWindow: {
    type: Number,
    required: true,
  },
  configuredIndicators: {
    type: Array,
    required: true,
  },
})

const emit = defineEmits(['remove-indicator'])

const chartHost = ref(null)
const chartWidth = ref(1)
const dojiMarks = ref([])
const selectedCandle = ref(
  props.candles.find((candle) => candle.timestamp === '2026-11-09T14:31:00Z') ??
    props.candles.at(-1),
)

let chart
let candleSeries
let volumeSeries
let shortSeries
let longSeries
let crossoverMarkers
let configuredSeries = new Map()
let resizeObserver
let renderedByTimestamp = new Map()
let candlesByTime = new Map()
let overlayFrame

const CHART_HEIGHT = 600
const VOLUME_PANE_HEIGHT = 140
const UP_COLOR = '#089981'
const DOWN_COLOR = '#f23645'
const FLAT_COLOR = '#64748b'

function toChartTime(timestamp) {
  return Math.floor(new Date(timestamp).getTime() / 1000)
}

function candleColor(candle) {
  if (candle.close > candle.open) return UP_COLOR
  if (candle.close < candle.open) return DOWN_COLOR
  return FLAT_COLOR
}

function toChartCandle(candle) {
  const color = candleColor(candle)
  return {
    time: toChartTime(candle.timestamp),
    open: candle.open,
    high: candle.high,
    low: candle.low,
    close: candle.close,
    color,
    borderColor: color,
    wickColor: color,
  }
}

function toChartVolume(candle) {
  return {
    time: toChartTime(candle.timestamp),
    value: candle.volume ?? 0,
    color: candle.volume === null ? 'rgba(100, 116, 139, 0)' : `${candleColor(candle)}99`,
  }
}

function isFlatCandle(candle) {
  return candle.open === candle.close && candle.high === candle.low && candle.open === candle.high
}

function dojiMarksFor(chartApi, series, source) {
  if (!chartApi || !series || !source.length) return []
  const positioned = source
    .map((candle) => ({
      candle,
      x: chartApi.timeScale().timeToCoordinate(toChartTime(candle.timestamp)),
      y: series.priceToCoordinate(candle.close),
    }))
    .filter((item) => item.x !== null && item.y !== null)
  const distances = positioned
    .slice(1)
    .map((item, index) => Math.abs(item.x - positioned[index].x))
    .filter((distance) => distance > 0)
  const spacing = distances.length ? Math.min(...distances) : 18
  const width = Math.min(24, Math.max(8, spacing * 0.62))
  return positioned
    .filter(({ candle }) => isFlatCandle(candle))
    .map(({ candle, x, y }) => ({
      timestamp: candle.timestamp,
      x,
      y,
      width,
      color: candleColor(candle),
    }))
}

function refreshDojiMarks() {
  if (!chart || !candleSeries || !chartHost.value) return
  chartWidth.value = Math.max(1, chartHost.value.clientWidth)
  dojiMarks.value = dojiMarksFor(chart, candleSeries, props.candles)
}

function scheduleDojiMarks() {
  cancelAnimationFrame(overlayFrame)
  overlayFrame = requestAnimationFrame(() => requestAnimationFrame(refreshDojiMarks))
}

function drawDojiMarksOnCanvas(canvas, marks, cssWidth, cssHeight) {
  const context = canvas.getContext('2d')
  if (!context || !marks.length) return
  const scaleX = canvas.width / cssWidth
  const scaleY = canvas.height / cssHeight
  for (const mark of marks) {
    context.beginPath()
    context.strokeStyle = mark.color
    context.lineWidth = Math.max(2, 2 * scaleY)
    context.moveTo((mark.x - mark.width / 2) * scaleX, mark.y * scaleY)
    context.lineTo((mark.x + mark.width / 2) * scaleX, mark.y * scaleY)
    context.stroke()
  }
}

function toLinePoint(point, field) {
  return {
    time: toChartTime(point.timestamp),
    value: point[field],
  }
}

function formatUtc(timestamp, options) {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    ...options,
  }).format(new Date(timestamp))
}

function formatButtonTime(timestamp) {
  return `${formatUtc(timestamp, {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })} UTC`
}

const selectedDate = computed(() =>
  selectedCandle.value
    ? formatUtc(selectedCandle.value.timestamp, {
        month: 'long',
        day: 'numeric',
        year: 'numeric',
      })
    : '—',
)

const selectedTime = computed(() =>
  selectedCandle.value
    ? formatUtc(selectedCandle.value.timestamp, {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      })
    : '—',
)

const selectedIsForming = computed(
  () => selectedCandle.value?.timestamp === props.formingTimestamp,
)

const selectedVolume = computed(() =>
  selectedCandle.value?.volume === null
    ? volumeUnavailableLabel(selectedCandle.value?.volume_status)
    : `${selectedCandle.value?.volume.toLocaleString() ?? '—'} shares`,
)

const flatCandleCount = computed(() => props.candles.filter(isFlatCandle).length)
const knownVolumeCount = computed(
  () => props.candles.filter((candle) => candle.volume !== null).length,
)
const feedDisabled = computed(
  () => props.mode === 'Live' && props.feedStatus.toLowerCase().includes('off'),
)

const selectedAverage = computed(() =>
  props.movingAverages.points.find(
    (point) => point.timestamp === selectedCandle.value?.timestamp,
  ),
)

const crossoverPoints = computed(() =>
  props.movingAverages.points.filter((point) => point.signal),
)

const selectedConfiguredIndicators = computed(() =>
  props.configuredIndicators.map((indicator) => ({
    ...indicator,
    selectedPoint: indicator.points?.find(
      (point) => point.timestamp === selectedCandle.value?.timestamp,
    ),
  })),
)

const indicatorColors = ['#355b83', '#8ab6d6', '#5f7f9f', '#abcbe2', '#24466b']

function configuredIndicatorColor(index) {
  return indicatorColors[index % indicatorColors.length]
}

function configuredIndicatorPane(indicator) {
  return indicator.type === 'sma' ? 0 : 2
}

function completedCandleCountAt(timestamp) {
  if (!timestamp) return 0
  return (props.movingAverages.points ?? []).filter(
    (point) => point.complete && point.timestamp <= timestamp,
  ).length
}

function formatAverage(value, window = null) {
  if (value !== null && value !== undefined) return value.toFixed(2)
  if (selectedIsForming.value) return 'Forming candle'
  if (window) {
    const remaining = Math.max(0, window - completedCandleCountAt(selectedCandle.value?.timestamp))
    if (remaining) return `Needs ${remaining} more close${remaining === 1 ? '' : 's'}`
  }
  return 'Unavailable'
}

function volumeUnavailableLabel(status) {
  if (status?.includes('baseline unavailable')) return 'Unavailable — first baseline'
  if (status?.includes('unknown volume')) return 'Unavailable — source baseline missing'
  if (status?.includes('volume missing')) return 'Unavailable — Yahoo omitted volume'
  if (status?.includes('total reset')) return 'Unavailable — session reset'
  return 'Unavailable'
}

function formatSignal(signal) {
  if (signal === 'upward') return 'Confirmed upward crossover'
  if (signal === 'downward') return 'Confirmed downward crossover'
  return 'No confirmed crossover'
}

function formatSelectedSignal(point) {
  if (point?.signal) return formatSignal(point.signal)
  if (point?.comparison === 'forming') return 'Waiting for candle close'
  if (point?.comparison === 'warmup') return 'Waiting for both SMAs'
  return 'No new crossover'
}

function selectCandle(candle) {
  selectedCandle.value = candle
  if (chart && candleSeries) {
    chart.setCrosshairPosition(candle.close, toChartTime(candle.timestamp), candleSeries)
  }
}

function selectCandleByTimestamp(timestamp) {
  const candle = props.candles.find((item) => item.timestamp === timestamp)
  if (candle) selectCandle(candle)
}

function syncChart(nextCandles) {
  if (!candleSeries || !volumeSeries) return

  const nextTimestamps = new Set(nextCandles.map((candle) => candle.timestamp))
  const removed = [...renderedByTimestamp].some(
    ([timestamp]) => !nextTimestamps.has(timestamp),
  )

  if (removed) {
    candleSeries.setData(nextCandles.map(toChartCandle))
    volumeSeries.setData(nextCandles.map(toChartVolume))
  } else {
    const latestRenderedTimestamp = [...renderedByTimestamp.keys()].at(-1)
    for (const candle of nextCandles) {
      const previous = renderedByTimestamp.get(candle.timestamp)
      if (JSON.stringify(previous) === JSON.stringify(candle)) continue
      const historicalUpdate = Boolean(
        latestRenderedTimestamp && candle.timestamp < latestRenderedTimestamp,
      )
      candleSeries.update(toChartCandle(candle), historicalUpdate)
      volumeSeries.update(toChartVolume(candle), historicalUpdate)
    }
  }

  renderedByTimestamp = new Map(
    nextCandles.map((candle) => [candle.timestamp, candle]),
  )
  candlesByTime = new Map(
    nextCandles.map((candle) => [toChartTime(candle.timestamp), candle]),
  )

  if (selectedCandle.value) {
    selectedCandle.value =
      renderedByTimestamp.get(selectedCandle.value.timestamp) ?? nextCandles.at(-1)
  } else if (nextCandles.length) {
    selectedCandle.value = nextCandles.at(-1)
  }
  scheduleDojiMarks()
}

function syncIndicators(movingAverages) {
  if (!shortSeries || !longSeries || !crossoverMarkers) return
  const points = movingAverages?.points ?? []
  shortSeries.setData(
    points.filter((point) => point.short !== null).map((point) => toLinePoint(point, 'short')),
  )
  longSeries.setData(
    points.filter((point) => point.long !== null).map((point) => toLinePoint(point, 'long')),
  )
  crossoverMarkers.setMarkers(
    points
      .filter((point) => point.signal)
      .map((point) => ({
        time: toChartTime(point.timestamp),
        position: point.signal === 'upward' ? 'belowBar' : 'aboveBar',
        shape: point.signal === 'upward' ? 'arrowUp' : 'arrowDown',
        color: point.signal === 'upward' ? UP_COLOR : DOWN_COLOR,
        text: point.signal === 'upward' ? 'SMA cross ↑' : 'SMA cross ↓',
      })),
  )
  scheduleDojiMarks()
}

function syncConfiguredIndicators(indicators) {
  if (!chart) return
  const nextIds = new Set(indicators.map((indicator) => indicator.id))
  for (const [id, series] of configuredSeries) {
    if (!nextIds.has(id)) {
      chart.removeSeries(series)
      configuredSeries.delete(id)
    }
  }

  indicators.forEach((indicator, index) => {
    let series = configuredSeries.get(indicator.id)
    if (!series) {
      series = chart.addSeries(
        LineSeries,
        {
          color: configuredIndicatorColor(index),
          lineWidth: 2,
          priceLineVisible: false,
          lastValueVisible: true,
        },
        configuredIndicatorPane(indicator),
      )
      configuredSeries.set(indicator.id, series)
    }
    series.setData(
      (indicator.points ?? [])
        .filter((point) => point.value !== null)
        .map((point) => toLinePoint(point, 'value')),
    )
  })
  chart.panes()[1]?.setHeight(VOLUME_PANE_HEIGHT)
  chart.panes()[2]?.setHeight(110)
  scheduleDojiMarks()
}

function nextPaint() {
  return new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
}

async function captureChartAt(candleTimestamp = null) {
  const selected = candleTimestamp
    ? props.candles.find((candle) => candle.timestamp === candleTimestamp)
    : selectedCandle.value
  if (!selected) throw new Error('Select a completed candle before asking about the chart.')
  if (selected.timestamp === props.formingTimestamp) {
    throw new Error('The selected candle is still forming. Select a completed candle.')
  }

  const frozenCandles = props.candles.filter(
    (candle) => candle.timestamp <= selected.timestamp,
  )
  if (!frozenCandles.length) throw new Error('No chart range is available for the selection.')

  const width = Math.min(Math.max(chartHost.value?.clientWidth ?? 0, 720), 1400)
  const captureHost = document.createElement('div')
  captureHost.setAttribute('aria-hidden', 'true')
  Object.assign(captureHost.style, {
    position: 'fixed',
    left: '-10000px',
    top: '0',
    width: `${width}px`,
    height: `${CHART_HEIGHT}px`,
    background: '#fffdf6',
  })
  document.body.appendChild(captureHost)

  let frozenChart
  try {
    frozenChart = createChart(captureHost, {
      width,
      height: CHART_HEIGHT,
      layout: {
        background: { type: ColorType.Solid, color: '#fffdf6' },
        textColor: '#52697d',
        attributionLogo: true,
        panes: {
          separatorColor: '#c9dfec',
          separatorHoverColor: '#8ab6d6',
        },
      },
      grid: {
        vertLines: { color: '#e7f2f8' },
        horzLines: { color: '#e7f2f8' },
      },
      rightPriceScale: { borderColor: '#c9dfec' },
      timeScale: {
        borderColor: '#c9dfec',
        timeVisible: true,
        secondsVisible: false,
        barSpacing: 18,
        rightOffset: 0.75,
      },
      localization: {
        timeFormatter: (time) =>
          new Intl.DateTimeFormat('en-US', {
            timeZone: 'UTC',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }).format(new Date(Number(time) * 1000)),
      },
    })

    const frozenCandlesSeries = frozenChart.addSeries(
      CandlestickSeries,
      {
        upColor: UP_COLOR,
        downColor: DOWN_COLOR,
        borderVisible: true,
        borderUpColor: UP_COLOR,
        borderDownColor: DOWN_COLOR,
        wickUpColor: UP_COLOR,
        wickDownColor: DOWN_COLOR,
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 },
      },
      0,
    )
    frozenCandlesSeries.setData(
      frozenCandles.map(toChartCandle),
    )

    const frozenShortSeries = frozenChart.addSeries(
      LineSeries,
      {
        color: '#2563eb99',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
      },
      0,
    )
    const frozenLongSeries = frozenChart.addSeries(
      LineSeries,
      {
        color: '#d9770699',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        priceLineVisible: false,
      },
      0,
    )
    const frozenPoints = (props.movingAverages.points ?? []).filter(
      (point) => point.timestamp <= selected.timestamp,
    )
    frozenShortSeries.setData(
      frozenPoints
        .filter((point) => point.short !== null)
        .map((point) => toLinePoint(point, 'short')),
    )
    frozenLongSeries.setData(
      frozenPoints
        .filter((point) => point.long !== null)
        .map((point) => toLinePoint(point, 'long')),
    )
    createSeriesMarkers(
      frozenCandlesSeries,
      frozenPoints
        .filter((point) => point.signal)
        .map((point) => ({
          time: toChartTime(point.timestamp),
          position: point.signal === 'upward' ? 'belowBar' : 'aboveBar',
          shape: point.signal === 'upward' ? 'arrowUp' : 'arrowDown',
          color: point.signal === 'upward' ? UP_COLOR : DOWN_COLOR,
          text: point.signal === 'upward' ? 'SMA cross ↑' : 'SMA cross ↓',
        })),
    )

    props.configuredIndicators.forEach((indicator, index) => {
      const line = frozenChart.addSeries(
        LineSeries,
        {
          color: configuredIndicatorColor(index),
          lineWidth: 2,
          priceLineVisible: false,
        },
        configuredIndicatorPane(indicator),
      )
      line.setData(
        (indicator.points ?? [])
          .filter(
            (point) => point.timestamp <= selected.timestamp && point.value !== null,
          )
          .map((point) => toLinePoint(point, 'value')),
      )
    })

    const frozenVolumeSeries = frozenChart.addSeries(
      HistogramSeries,
      { priceFormat: { type: 'volume' }, priceScaleId: 'right' },
      1,
    )
    frozenVolumeSeries.setData(
      frozenCandles.map(toChartVolume),
    )
    frozenChart.timeScale().fitContent()
    frozenChart.panes()[1]?.setHeight(VOLUME_PANE_HEIGHT)
    frozenChart.panes()[2]?.setHeight(110)
    await nextPaint()

    const canvas = frozenChart.takeScreenshot(true)
    drawDojiMarksOnCanvas(
      canvas,
      dojiMarksFor(frozenChart, frozenCandlesSeries, frozenCandles),
      width,
      CHART_HEIGHT,
    )
    const imageDataUrl = canvas.toDataURL('image/png')
    return {
      image_data_url: imageDataUrl,
      context: {
        symbol: props.symbol,
        timeframe: props.timeframeCode,
        cutoff: selected.timestamp,
        range_from: frozenCandles[0].timestamp,
        range_to: selected.timestamp,
        candle_count: frozenCandles.length,
        selected_complete: true,
        short_window: props.shortWindow,
        long_window: props.longWindow,
        indicator_names: props.configuredIndicators.map((indicator) => indicator.name),
      },
    }
  } finally {
    frozenChart?.remove()
    captureHost.remove()
  }
}

function captureSelectedChart() {
  return captureChartAt()
}

async function refreshLayout() {
  await nextTick()
  if (!chart || !chartHost.value) return
  const width = Math.floor(chartHost.value.clientWidth)
  if (width <= 0) return
  chart.resize(width, CHART_HEIGHT)
  chart.timeScale().fitContent()
  scheduleDojiMarks()
}

defineExpose({ captureChartAt, captureSelectedChart, refreshLayout })

onMounted(async () => {
  await nextTick()

  chart = createChart(chartHost.value, {
    width: chartHost.value.clientWidth,
    height: CHART_HEIGHT,
    layout: {
      background: { type: ColorType.Solid, color: '#fffdf6' },
      textColor: '#52697d',
      attributionLogo: true,
      panes: {
        separatorColor: '#c9dfec',
        separatorHoverColor: '#8ab6d6',
      },
    },
    grid: {
      vertLines: { color: '#e7f2f8' },
      horzLines: { color: '#e7f2f8' },
    },
    crosshair: {
      mode: CrosshairMode.Normal,
    },
    rightPriceScale: {
      borderColor: '#c9dfec',
    },
    timeScale: {
      borderColor: '#c9dfec',
      timeVisible: true,
      secondsVisible: false,
      barSpacing: 18,
      rightOffset: 0.75,
    },
    localization: {
      timeFormatter: (time) =>
        new Intl.DateTimeFormat('en-US', {
          timeZone: 'UTC',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
          hour12: false,
        }).format(new Date(Number(time) * 1000)),
    },
  })

  candleSeries = chart.addSeries(
    CandlestickSeries,
    {
      upColor: UP_COLOR,
      downColor: DOWN_COLOR,
      borderVisible: true,
      borderUpColor: UP_COLOR,
      borderDownColor: DOWN_COLOR,
      wickUpColor: UP_COLOR,
      wickDownColor: DOWN_COLOR,
      priceFormat: {
        type: 'price',
        precision: 2,
        minMove: 0.01,
      },
    },
    0,
  )

  shortSeries = chart.addSeries(
    LineSeries,
    {
      color: '#2563eb99',
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      priceLineVisible: false,
      lastValueVisible: true,
    },
    0,
  )

  longSeries = chart.addSeries(
    LineSeries,
    {
      color: '#d9770699',
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      priceLineVisible: false,
      lastValueVisible: true,
    },
    0,
  )

  crossoverMarkers = createSeriesMarkers(candleSeries, [])

  volumeSeries = chart.addSeries(
    HistogramSeries,
    {
      priceFormat: { type: 'volume' },
      priceScaleId: 'right',
    },
    1,
  )

  syncChart(props.candles)
  syncIndicators(props.movingAverages)
  syncConfiguredIndicators(props.configuredIndicators)
  chart.timeScale().fitContent()
  chart.panes()[1]?.setHeight(VOLUME_PANE_HEIGHT)
  scheduleDojiMarks()

  chart.subscribeCrosshairMove((parameter) => {
    if (parameter.time !== undefined) {
      const candle = candlesByTime.get(Number(parameter.time))
      if (candle) {
        selectedCandle.value = candle
      }
    }
  })

  if (selectedCandle.value) {
    selectCandle(selectedCandle.value)
  }

  chart.timeScale().subscribeVisibleLogicalRangeChange(scheduleDojiMarks)

  resizeObserver = new ResizeObserver(([entry]) => {
    chart.resize(Math.floor(entry.contentRect.width), CHART_HEIGHT)
    scheduleDojiMarks()
  })
  resizeObserver.observe(chartHost.value)
})

watch(
  () => props.candles,
  (nextCandles) => syncChart(nextCandles),
  { deep: true },
)

watch(
  () => props.configuredIndicators,
  (nextIndicators) => syncConfiguredIndicators(nextIndicators),
  { deep: true },
)

watch(
  () => props.movingAverages,
  (nextMovingAverages) => syncIndicators(nextMovingAverages),
  { deep: true },
)

onBeforeUnmount(() => {
  cancelAnimationFrame(overlayFrame)
  chart?.timeScale().unsubscribeVisibleLogicalRangeChange(scheduleDojiMarks)
  resizeObserver?.disconnect()
  chart?.remove()
})
</script>

<template>
  <section class="market-card" aria-labelledby="market-chart-title">
    <header class="chart-heading">
      <div>
        <p class="eyebrow">{{ symbol }} · {{ timeframe }} · UTC</p>
        <h2 id="market-chart-title">{{ mode }} candlesticks and volume</h2>
      </div>
      <span class="sample-badge">{{ source }}</span>
    </header>

    <div v-if="selectedCandle" class="chart-quote-strip" aria-label="Selected candle OHLCV">
      <strong>{{ symbol }}</strong>
      <span>O <b>{{ selectedCandle.open.toFixed(2) }}</b></span>
      <span>H <b>{{ selectedCandle.high.toFixed(2) }}</b></span>
      <span>L <b>{{ selectedCandle.low.toFixed(2) }}</b></span>
      <span>C <b>{{ selectedCandle.close.toFixed(2) }}</b></span>
      <span>Vol <b>{{ selectedCandle.volume?.toLocaleString() ?? 'unavailable' }}</b></span>
      <em>{{ selectedIsForming ? 'forming' : 'complete' }}</em>
    </div>

    <div class="indicator-legend" aria-label="Moving average legend">
      <span class="candle-key"><i class="up-candle"></i>Rising candle</span>
      <span class="candle-key"><i class="down-candle"></i>Falling candle</span>
      <span class="candle-key"><i class="flat-candle"></i>Flat / one-price doji</span>
      <span><i class="short-line"></i>SMA({{ shortWindow }}) short</span>
      <span><i class="long-line"></i>SMA({{ longWindow }}) long</span>
      <span v-for="(indicator, index) in configuredIndicators" :key="indicator.id">
        <i :style="{ background: configuredIndicatorColor(index) }"></i>
        {{ indicator.name }} ({{ indicator.settings.window }})
        <template v-if="configuredIndicatorPane(indicator) !== 0">· separate pane</template>
      </span>
      <span>Completed candles only</span>
    </div>

    <div class="chart-stage">
      <div
        ref="chartHost"
        class="chart-host"
        :aria-label="`${mode} ${symbol} ${timeframe} candlesticks with aligned volume bars`"
      ></div>
      <svg
        class="doji-layer"
        :viewBox="`0 0 ${chartWidth} ${CHART_HEIGHT}`"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        <line
          v-for="mark in dojiMarks"
          :key="mark.timestamp"
          data-testid="doji-mark"
          :x1="mark.x - mark.width / 2"
          :x2="mark.x + mark.width / 2"
          :y1="mark.y"
          :y2="mark.y"
          :stroke="mark.color"
          stroke-width="2"
        />
      </svg>
      <p v-if="candles.length === 0" class="waiting-message">
        <template v-if="feedDisabled">
          <strong>Yahoo feed is disabled.</strong>
          <span>Restart FastAPI with ./scripts/start-live, then refresh data.</span>
        </template>
        <span v-else>Waiting for the first {{ mode.toLowerCase() }} {{ symbol }} observation…</span>
      </p>
    </div>

    <p v-if="flatCandleCount" class="chart-data-note">
      {{ flatCandleCount }} one-price minute{{ flatCandleCount === 1 ? '' : 's' }} use a neutral
      doji line. No candle body or price movement is invented; exact source OHLC values remain
      unchanged below.
    </p>
    <p v-if="candles.length && knownVolumeCount === 0" class="chart-data-note volume-unavailable">
      Volume is unavailable for this range, so no volume bars are invented.
    </p>

    <div class="minute-selector">
      <label for="candle-time-select">Inspect candle</label>
      <select
        id="candle-time-select"
        aria-label="Inspect candle time"
        :value="selectedCandle?.timestamp ?? ''"
        :disabled="candles.length === 0"
        @change="selectCandleByTimestamp($event.target.value)"
      >
        <option v-if="candles.length === 0" value="">No candle times available</option>
        <option v-for="candle in candles" :key="candle.timestamp" :value="candle.timestamp">
          {{ formatButtonTime(candle.timestamp) }}
        </option>
      </select>
    </div>

    <aside v-if="selectedCandle" class="inspector" aria-live="polite">
      <div class="inspector-time">
        <span>{{ selectedIsForming ? 'Selected forming candle' : 'Selected completed candle' }}</span>
        <strong>{{ selectedDate }} · {{ selectedTime }} UTC</strong>
        <code>{{ selectedCandle.timestamp }}</code>
      </div>
      <dl>
        <div><dt>Open</dt><dd>{{ selectedCandle.open.toFixed(2) }}</dd></div>
        <div><dt>High</dt><dd>{{ selectedCandle.high.toFixed(2) }}</dd></div>
        <div><dt>Low</dt><dd>{{ selectedCandle.low.toFixed(2) }}</dd></div>
        <div><dt>Close</dt><dd>{{ selectedCandle.close.toFixed(2) }}</dd></div>
        <div><dt>Volume</dt><dd>{{ selectedVolume }}</dd></div>
      </dl>
      <dl class="indicator-values">
        <div>
          <dt>SMA({{ shortWindow }})</dt>
          <dd>{{ formatAverage(selectedAverage?.short, shortWindow) }}</dd>
        </div>
        <div>
          <dt>SMA({{ longWindow }})</dt>
          <dd>{{ formatAverage(selectedAverage?.long, longWindow) }}</dd>
        </div>
        <div>
          <dt>Signal</dt>
          <dd>{{ formatSelectedSignal(selectedAverage) }}</dd>
        </div>
      </dl>
    </aside>

    <section
      v-if="selectedConfiguredIndicators.length"
      class="configured-inspector"
      aria-label="Configured indicator values"
    >
      <article v-for="indicator in selectedConfiguredIndicators" :key="indicator.id">
        <div class="configured-indicator-heading">
          <strong>{{ indicator.name }}</strong>
          <button
            type="button"
            :aria-label="`Remove ${indicator.name}`"
            @click="emit('remove-indicator', indicator.id)"
          >
            Remove
          </button>
        </div>
        <span>
          {{ formatAverage(indicator.selectedPoint?.value, indicator.settings.window) }}
          {{ indicator.units ? `· ${indicator.units}` : '' }}
        </span>
        <small>
          {{ indicator.label ?? indicator.type }} · window {{ indicator.settings.window }} ·
          {{ indicator.selectedPoint?.status ?? 'warmup' }}
        </small>
      </article>
    </section>

    <section class="crossover-summary" aria-labelledby="crossover-summary-title">
      <div>
        <strong id="crossover-summary-title">Confirmed crossovers</strong>
        <span>{{ crossoverPoints.length }} marker{{ crossoverPoints.length === 1 ? '' : 's' }}</span>
      </div>
      <p v-if="crossoverPoints.length === 0">
        No completed-candle crossover is available for these windows.
      </p>
      <article
        v-for="point in crossoverPoints"
        :key="`${point.timestamp}-${point.signal}`"
        :class="`signal-${point.signal}`"
        :aria-label="`${formatSignal(point.signal)} at ${formatButtonTime(point.timestamp)}`"
      >
        <strong>{{ point.signal === 'upward' ? '↑ Upward' : '↓ Downward' }}</strong>
        <span>{{ formatButtonTime(point.timestamp) }}</span>
        <span>
          {{ formatAverage(point.short) }} / {{ formatAverage(point.long) }}
        </span>
      </article>
    </section>

    <div class="candle-state" aria-live="polite">
      <strong>{{ formingTimestamp ? 'Latest candle is still forming' : 'Latest candle is complete' }}</strong>
      <span v-if="coverage">
        Coverage: {{ coverage.observed_minutes }}/{{ coverage.expected_minutes }} minutes
        ({{ coverage.status }})
      </span>
    </div>

    <footer class="attribution">
      <span>Charts powered by</span>
      <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">
        TradingView Lightweight Charts™
      </a>
      <span>·</span>
      <a
        href="https://tradingview.github.io/lightweight-charts/docs"
        target="_blank"
        rel="noreferrer"
      >
        Documentation
      </a>
    </footer>
  </section>
</template>

<style scoped>
.market-card {
  overflow: hidden;
  border: 1px solid #273852;
  border-radius: 1.1rem;
  background: #0d1627;
  box-shadow: 0 1.5rem 4rem rgb(3 10 22 / 24%);
}

.chart-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 1.35rem 1.5rem 0.9rem;
  color: #f6f8fc;
}

.eyebrow {
  margin: 0 0 0.4rem;
  color: #8ea4c3;
  font-size: 0.75rem;
  font-weight: 800;
  letter-spacing: 0.12em;
}

h2 {
  margin: 0;
  font-size: clamp(1.15rem, 2vw, 1.55rem);
}

.sample-badge {
  flex: none;
  padding: 0.45rem 0.7rem;
  border: 1px solid #4b6384;
  border-radius: 999px;
  color: #b9cae2;
  font-size: 0.78rem;
  font-weight: 700;
}

.indicator-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem 1.1rem;
  padding: 0 1.5rem 0.8rem;
  color: #9fb2cd;
  font-size: 0.76rem;
  font-weight: 700;
}

.indicator-legend span {
  display: inline-flex;
  align-items: center;
  gap: 0.42rem;
}

.indicator-legend i {
  width: 1.4rem;
  height: 0.18rem;
  border-radius: 999px;
}

.short-line {
  background: #57b4ff;
}

.long-line {
  background: #f1c56b;
}

.chart-host {
  width: 100%;
  min-height: 520px;
}

.waiting-message {
  position: absolute;
  z-index: 4;
  inset: 0;
  display: grid;
  place-content: center;
  gap: 0.35rem;
  margin: 0;
  padding: 2rem;
  color: #8ea4c3;
  text-align: center;
  pointer-events: none;
}

.minute-selector {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem;
  padding: 0.95rem 1.5rem;
  border-top: 1px solid #273852;
  color: #8ea4c3;
  font-size: 0.8rem;
  font-weight: 700;
}

.minute-selector select {
  min-width: 12rem;
  max-width: 100%;
  padding: 0.5rem 0.7rem;
  border: 1px solid #3a4d6b;
  border-radius: 0.5rem;
  background: #14223a;
  color: #dce6f5;
  font: inherit;
  cursor: pointer;
}

.minute-selector select:hover,
.minute-selector select:focus {
  border-color: #57b4ff;
  background: #173657;
  color: #ffffff;
  outline: none;
}

.inspector {
  display: grid;
  grid-template-columns: 1fr;
  gap: 1rem;
  padding: 1.25rem 1.5rem;
  border-top: 1px solid #273852;
  background: #111e32;
  color: #f7f9fd;
}

.indicator-values {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.inspector dl div,
.indicator-values dd {
  min-width: 0;
  overflow-wrap: anywhere;
  line-height: 1.25;
}

.indicator-values dd {
  font-size: 0.78rem;
}

.configured-inspector {
  display: flex;
  flex-wrap: wrap;
  gap: 0.65rem;
  padding: 0.85rem 1.5rem;
  border-top: 1px solid #273852;
  background: #101b2d;
  color: #afbdd1;
}

.configured-inspector article {
  display: grid;
  gap: 0.2rem;
  min-width: 12rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid #334762;
  border-radius: 0.55rem;
  background: #0d1829;
}

.configured-indicator-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.configured-indicator-heading button {
  padding: 0.25rem 0.45rem;
  border: 1px solid #536b8b;
  border-radius: 0.4rem;
  background: transparent;
  color: #afbdd1;
  font: inherit;
  font-size: 0.68rem;
  font-weight: 800;
  cursor: pointer;
}

.configured-indicator-heading button:hover,
.configured-indicator-heading button:focus-visible {
  border-color: #ff7183;
  color: #ff7183;
  outline: none;
}

.configured-inspector strong {
  color: #f6f8fc;
}

.configured-inspector span {
  color: #8ecbff;
  font-weight: 800;
}

.configured-inspector small {
  color: #8195b1;
}

.crossover-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
  padding: 0.85rem 1.5rem;
  border-top: 1px solid #273852;
  background: #0b1423;
  color: #afbdd1;
  font-size: 0.76rem;
}

.crossover-summary > div {
  display: grid;
  gap: 0.15rem;
  margin-right: 0.3rem;
}

.crossover-summary > div strong {
  color: #f6f8fc;
}

.crossover-summary p {
  margin: 0;
}

.crossover-summary article {
  display: grid;
  grid-template-columns: auto auto;
  gap: 0.15rem 0.55rem;
  min-width: 9rem;
  padding: 0.5rem 0.65rem;
  border: 1px solid #3a4d6b;
  border-radius: 0.55rem;
  background: #14223a;
}

.crossover-summary article span:last-child {
  grid-column: 1 / -1;
}

.signal-upward strong {
  color: #35d399;
}

.signal-downward strong {
  color: #ff7183;
}

.candle-state {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.5rem 1rem;
  padding: 0.8rem 1.5rem;
  border-top: 1px solid #273852;
  color: #9fb2cd;
  font-size: 0.78rem;
}

.candle-state strong {
  color: #f1c56b;
}

.inspector-time {
  display: grid;
  align-content: center;
  gap: 0.3rem;
}

.inspector-time span,
dt {
  color: #8ea4c3;
  font-size: 0.7rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.inspector-time code {
  color: #aebed6;
  font-size: 0.74rem;
}

dl {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.65rem;
  margin: 0;
}

dl div {
  min-width: 0;
  padding: 0.75rem;
  border: 1px solid #2a3d59;
  border-radius: 0.6rem;
  background: #0d1829;
}

dt,
dd {
  margin: 0;
}

dd {
  margin-top: 0.35rem;
  font-weight: 800;
}

.attribution {
  display: flex;
  flex-wrap: wrap;
  gap: 0.35rem;
  padding: 0.8rem 1.5rem 1rem;
  color: #778ca9;
  font-size: 0.75rem;
}

.attribution a {
  color: #8ecbff;
}

@media (max-width: 760px) {
  .inspector {
    grid-template-columns: 1fr;
  }

  dl {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .indicator-values {
    grid-template-columns: 1fr;
  }
}

/* Keep price action visually primary, matching the supplied TradingView examples. */
.market-card {
  border-color: #cbd5e1;
  background: #ffffff;
  box-shadow: 0 1rem 2.75rem rgb(15 23 42 / 10%);
}

.chart-heading {
  color: #0f172a;
}

.eyebrow {
  color: #64748b;
}

.sample-badge {
  border-color: #cbd5e1;
  background: #f8fafc;
  color: #475569;
}

.chart-quote-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem 0.9rem;
  padding: 0 1.5rem 0.75rem;
  color: #475569;
  font-size: 0.78rem;
}

.chart-quote-strip strong,
.chart-quote-strip b {
  color: #0f172a;
}

.chart-quote-strip em {
  padding: 0.15rem 0.45rem;
  border-radius: 999px;
  background: #e2e8f0;
  color: #475569;
  font-style: normal;
  font-weight: 800;
}

.indicator-legend {
  color: #475569;
}

.indicator-legend .candle-key i {
  width: 0.72rem;
  height: 1rem;
  border-radius: 1px;
}

.indicator-legend .candle-key .up-candle {
  background: #089981;
}

.indicator-legend .candle-key .down-candle {
  background: #f23645;
}

.indicator-legend .candle-key .flat-candle {
  height: 0.15rem;
  background: #64748b;
}

.short-line {
  background: #2563eb99;
}

.long-line {
  background: #d9770699;
}

.chart-stage {
  position: relative;
  height: 600px;
  border-block: 1px solid #e2e8f0;
  background: #ffffff;
}

.chart-host {
  min-height: 600px;
}

.doji-layer {
  position: absolute;
  z-index: 3;
  inset: 0;
  width: 100%;
  height: 600px;
  pointer-events: none;
}

.chart-data-note {
  margin: 0;
  padding: 0.65rem 1.5rem;
  border-bottom: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 0.76rem;
}

.volume-unavailable {
  color: #7c2d12;
}

.waiting-message {
  color: #64748b;
}

.minute-selector {
  border-top-color: #e2e8f0;
  color: #64748b;
}

.minute-selector select {
  border-color: #cbd5e1;
  background: #f8fafc;
  color: #334155;
}

.minute-selector select:hover,
.minute-selector select:focus {
  border-color: #2563eb;
  background: #dbeafe;
  color: #1e3a8a;
}

.inspector {
  border-top-color: #e2e8f0;
  background: #f8fafc;
  color: #0f172a;
}

.configured-inspector {
  border-top-color: #e2e8f0;
  background: #ffffff;
  color: #475569;
}

.configured-inspector article,
dl div {
  border-color: #dbe3ec;
  background: #ffffff;
}

.configured-inspector strong,
.crossover-summary > div strong {
  color: #0f172a;
}

.configured-inspector span {
  color: #2563eb;
}

.configured-indicator-heading button {
  border-color: #cbd5e1;
  color: #475569;
  background: #ffffff;
}

.configured-indicator-heading button:hover,
.configured-indicator-heading button:focus-visible {
  border-color: #dc2626;
  color: #b91c1c;
}

.configured-inspector small,
.inspector-time span,
dt {
  color: #64748b;
}

.inspector-time code {
  color: #475569;
}

.crossover-summary {
  border-top-color: #e2e8f0;
  background: #f8fafc;
  color: #475569;
}

.crossover-summary article {
  border-color: #cbd5e1;
  background: #ffffff;
}

.signal-upward strong {
  color: #047857;
}

.signal-downward strong {
  color: #be123c;
}

.candle-state {
  border-top-color: #e2e8f0;
  color: #475569;
}

.candle-state strong {
  color: #92400e;
}

.attribution {
  color: #64748b;
}

.attribution a {
  color: #2563eb;
}

/* Match the surrounding ivory, baby-blue, and navy workstation theme. */
.market-card {
  border-color: #c8dfeb;
  background: #fffdf6;
  color: #17324d;
  box-shadow: 0 0.7rem 1.8rem rgb(23 50 77 / 7%);
}

.chart-heading,
.chart-quote-strip,
.indicator-legend,
.chart-data-note,
.minute-selector,
.inspector,
.configured-inspector,
.crossover-summary,
.candle-state,
.attribution {
  border-color: #c8dfeb;
}

.chart-heading,
.inspector,
.crossover-summary,
.chart-data-note {
  background: #edf7fc;
}

.chart-heading h2,
.chart-quote-strip strong,
.inspector-time strong,
.configured-inspector strong,
.crossover-summary > div strong {
  color: #17324d;
}

.chart-heading .eyebrow,
.chart-quote-strip,
.indicator-legend,
.minute-selector,
.configured-inspector,
.crossover-summary,
.candle-state,
.attribution,
dt,
.inspector-time span,
.configured-inspector small {
  color: #61788c;
}

.sample-badge,
.chart-quote-strip em,
.minute-selector select,
.configured-inspector article,
.configured-indicator-heading button,
dl div,
.crossover-summary article {
  border-color: #c8dfeb;
  background: #fffdf6;
  color: #17324d;
}

.sample-badge,
.chart-quote-strip em {
  background: #dceff8;
}

.minute-selector select:hover,
.minute-selector select:focus,
.configured-indicator-heading button:hover,
.configured-indicator-heading button:focus-visible {
  border-color: #9fc5d9;
  background: #dceff8;
  color: #17324d;
}

.chart-stage,
.chart-host,
.configured-inspector,
.candle-state,
.attribution {
  background: #fffdf6;
}

.attribution a,
.configured-inspector span {
  color: #2f5675;
}
</style>

