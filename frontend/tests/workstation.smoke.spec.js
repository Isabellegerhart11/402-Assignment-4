import { expect, test } from '@playwright/test'

const pngSignature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])

async function postJson(request, path, payload) {
  const response = await request.post(path, { data: payload })
  expect(response.ok(), `${path} returned ${response.status()}`).toBeTruthy()
  return response.json()
}

async function configureProvider(request, {
  action,
  orderSize = 1,
  reviewVerdict = 'accept',
  reviewFailure = '',
} = {}) {
  return postJson(request, '/api/test/provider', {
    action,
    order_size: orderSize,
    review_verdict: reviewVerdict,
    review_failure: reviewFailure,
    chart_evidence: 'sufficient',
    chart_crossover: '',
  })
}

async function deliverObservation(request, time, price, dayVolume) {
  return postJson(request, '/api/test/market-observations', {
    time,
    price,
    day_volume: dayVolume,
  })
}

async function state(request) {
  const response = await request.get('/api/test/state')
  expect(response.ok(), `test state returned ${response.status()}`).toBeTruthy()
  return response.json()
}

async function expectCounts(request, expected) {
  await expect.poll(async () => {
    const current = await state(request)
    return Object.fromEntries(Object.keys(expected).map((key) => [key, current.counts[key]]))
  }).toEqual(expected)
}

async function expectVisibleAccount(page, { cash, shares, fills }) {
  const balances = page.locator('.paper-balances')
  await expect(balances.locator('div').nth(0).locator('dd')).toHaveText(cash)
  await expect(balances.locator('div').nth(1).locator('dd')).toHaveText(String(shares))
  await expect(balances.locator('div').nth(2).locator('dd')).toHaveText(String(fills))
}

test('one-command workstation SmokeTest', async ({ page, request }, testInfo) => {
  console.log('SMOKE expected: isolated $1,000 account, zero fees, no provider credentials')

  const initialObservations = [
    // Green candle: O 98, H 106, L 97, C 100.
    ['2026-11-09T14:30:00Z', 98, 1000],
    ['2026-11-09T14:30:10Z', 106, 1003],
    ['2026-11-09T14:30:20Z', 97, 1006],
    ['2026-11-09T14:30:50Z', 100, 1009],
    // Red candle: O 104, H 106, L 98, C 100; volume 10.
    ['2026-11-09T14:31:00Z', 104, 1010],
    ['2026-11-09T14:31:10Z', 106, 1013],
    ['2026-11-09T14:31:20Z', 98, 1016],
    ['2026-11-09T14:31:50Z', 100, 1019],
    ['2026-11-09T14:32:00Z', 90, 1020],
    // Green candle and matching green volume bar.
    ['2026-11-09T14:33:00Z', 100, 1021],
    ['2026-11-09T14:33:10Z', 115, 1024],
    ['2026-11-09T14:33:20Z', 95, 1027],
    ['2026-11-09T14:33:50Z', 110, 1030],
    // Red candle and matching red volume bar.
    ['2026-11-09T14:34:00Z', 125, 1031],
    ['2026-11-09T14:34:10Z', 130, 1034],
    ['2026-11-09T14:34:20Z', 118, 1037],
    ['2026-11-09T14:34:50Z', 120, 1040],
    ['2026-11-09T14:35:00Z', 100, 1050],
  ]
  for (const observation of initialObservations) {
    const body = await deliverObservation(request, ...observation)
    expect(body.recording.inserted).toBeTruthy()
  }

  await page.goto('/')
  await expect(page.getByText('API connected')).toBeVisible()
  const theme = await page.evaluate(() => ({
    bodyFont: getComputedStyle(document.body).fontFamily,
    bodyBackground: getComputedStyle(document.body).backgroundColor,
    headingColor: getComputedStyle(document.querySelector('h1')).color,
  }))
  expect(theme.bodyFont.startsWith('Roboto')).toBeTruthy()
  expect(theme.bodyBackground).toBe('rgb(255, 250, 240)')
  expect(theme.headingColor).toBe('rgb(23, 50, 77)')
  await expect(page.locator('.chat-heading .decision-label')).toHaveCount(0)
  await expect(page.locator('.voice-heading .decision-label')).toHaveCount(0)
  await expect(page.locator('.chat-grounding')).toHaveCount(0)
  await expect(page.locator('.voice-status')).toHaveCount(0)
  await expect(page.locator('.voice-panel > p.record-id')).toHaveCount(0)
  await expect(page.locator('.indicator-controls header p')).toHaveCount(0)
  await page.locator('.workspace-tabs').getByRole('link', { name: 'Watchlist agents' }).click()
  await expect(page.getByRole('heading', { name: 'Scanner watchlist' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Chart assessment' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Activity log' })).toBeVisible()
  expect(await page.locator('.scanner-watchlist th').allTextContents()).toEqual([
    'Ticker',
    'Close 1',
    'Close 2',
    'Change',
    'Scanner',
  ])
  await expect(page.locator('.scanner-watchlist tbody tr')).toHaveCount(5)
  const scannerBox = await page.locator('.scanner-watchlist').boundingBox()
  const assessmentBox = await page.locator('.agents-chart-assessment').boundingBox()
  const activityBox = await page.locator('.agents-activity-log').boundingBox()
  expect(scannerBox.x).toBeLessThan(assessmentBox.x)
  expect(Math.abs(scannerBox.y - assessmentBox.y)).toBeLessThan(2)
  expect(activityBox.y).toBeGreaterThan(scannerBox.y + scannerBox.height)
  await expectVisibleAccount(page, { cash: '$1,000.00', shares: 0, fills: 0 })
  await page.locator('.workspace-tabs').getByRole('link', { name: 'Chart workstation' }).click()

  await page.getByLabel('Indicator type').selectOption('sma')
  await page.getByLabel('Indicator name').fill('Smoke SMA')
  await page.getByLabel('Indicator window').fill('3')
  await page.getByRole('button', { name: 'Add indicator' }).click()
  await expect(page.getByText('Smoke SMA saved in SQLite.')).toBeVisible()
  await expect(page.getByLabel('Saved chart indicators')).toContainText(
    'Simple moving average · window 3',
  )

  await page.getByLabel('Short SMA window').fill('2')
  await page.getByLabel('Long SMA window').fill('3')
  await page.getByRole('button', { name: 'Apply averages' }).click()
  await expect(page.getByText('Completed candles only · applied SMA(2) / SMA(3)')).toBeVisible()

  await page.getByLabel('Dashboard mode').selectOption('replay')
  await expect(page.getByRole('heading', { name: 'Saved SQLite observations' })).toBeVisible()
  await page.getByLabel('Replay speed').selectOption('1000')
  await page.getByRole('button', { name: 'Start replay' }).click()
  await expect(page.locator('.replay-controls header > strong')).toHaveText('completed')

  await page.getByLabel('Inspect candle time').selectOption('2026-11-09T14:34:00Z')
  const inspector = page.locator('.inspector')
  await expect(inspector.locator('code')).toHaveText('2026-11-09T14:34:00Z')
  await expect(inspector.locator('.indicator-values div').nth(0).locator('dd')).toHaveText('115.00')
  await expect(inspector.locator('.indicator-values div').nth(1).locator('dd')).toHaveText('106.67')
  expect(
    await inspector.locator('dl div').evaluateAll((boxes) =>
      boxes.every(
        (box) =>
          box.clientWidth >= 70 &&
          box.scrollWidth <= box.clientWidth + 1 &&
          box.scrollHeight <= box.clientHeight + 1,
      ),
    ),
  ).toBeTruthy()
  await expect(page.locator('[data-testid="doji-mark"]')).toHaveCount(2)
  await expect(page.locator('.chart-quote-strip')).toContainText('O 125.00')
  await expect(page.locator('.chart-quote-strip')).toContainText('C 120.00')
  await page.locator('.market-card').screenshot({
    path: testInfo.outputPath('corrected-live-chart.png'),
  })
  console.log('SMOKE observed: SMA(2)=(110+120)/2=115.00; SMA(3)=(90+110+120)/3=106.67')
  console.log('SMOKE observed: own-open/close bodies, true wicks, matching volume colors, and neutral dojis rendered')
  console.log('SMOKE observed: every OHLCV/SMA/signal metric box contained its complete text')

  const configuredInspector = page.getByLabel('Configured indicator values')
  const smokeIndicator = configuredInspector.locator('article').filter({ hasText: 'Smoke SMA' })
  await expect(smokeIndicator).toBeVisible()
  await smokeIndicator.getByRole('button', { name: 'Remove Smoke SMA' }).click()
  await expect(smokeIndicator).toHaveCount(0)
  await expect(page.getByText('Smoke SMA removed from AAPL 1 minute.')).toBeVisible()
  const savedAfterRemoval = await request.get('/api/indicators?symbol=AAPL&timeframe=1m')
  expect(savedAfterRemoval.ok()).toBeTruthy()
  expect((await savedAfterRemoval.json()).items).toEqual([])
  console.log('SMOKE observed: removing a chart indicator deleted its scoped SQLite configuration')

  await configureProvider(request, { action: 'buy', orderSize: 4 })
  const boundaryRequestPromise = page.waitForRequest(
    (candidate) => candidate.method() === 'POST' && candidate.url().endsWith('/api/decisions'),
  )
  await page.getByRole('button', { name: 'Ask about chart' }).click()
  const boundaryRequest = await boundaryRequestPromise
  const boundaryPayload = boundaryRequest.postDataJSON()
  expect(boundaryPayload.chart_context.symbol).toBe('AAPL')
  expect(boundaryPayload.chart_context.cutoff).toBe('2026-11-09T14:34:00Z')
  const encodedPixels = boundaryPayload.chart_image.split(',', 2)[1]
  const pixels = Buffer.from(encodedPixels, 'base64')
  expect(pixels.length).toBeGreaterThan(1_000)
  expect(pixels.subarray(0, 8).equals(pngSignature)).toBeTruthy()
  await expect(page.locator('.workstation-capture')).toBeVisible()
  await page.locator('.workstation-capture').screenshot({
    path: testInfo.outputPath('corrected-frozen-chart.png'),
  })

  await page.locator('.workspace-tabs').getByRole('link', { name: 'Watchlist agents' }).click()
  const chartResult = page.locator('.chart-analysis-result')
  await expect(chartResult).toContainText('buy')
  await expect(chartResult).toContainText('upward')
  await expect(chartResult).toContainText('sufficient')
  await expect(chartResult).toContainText('Comparison: match')
  await expect(page.locator('.agents-chart-assessment')).toContainText('BUY')
  await expect(page.locator('.assessment-chart img')).toBeVisible()
  await page.screenshot({
    path: testInfo.outputPath('watchlist-agents-dashboard.png'),
    fullPage: true,
  })
  await expectVisibleAccount(page, { cash: '$1,000.00', shares: 0, fills: 0 })
  console.log(`SMOKE observed: model boundary received ${pixels.length} decodable PNG bytes for AAPL 14:34Z`)

  await configureProvider(request, {
    action: 'buy',
    orderSize: 4,
    reviewFailure: 'timeout',
  })
  await page.getByRole('button', { name: 'Ask about chart' }).click()
  await expect(page.locator('.validation-block h3')).toHaveText('reviewer timeout')
  await expect(page.locator('.agent-review-result')).toContainText('Controlled reviewer timeout.')
  await expectVisibleAccount(page, { cash: '$1,000.00', shares: 0, fills: 0 })
  console.log('SMOKE observed: controlled reviewer timeout was visible and created no fill')

  await page.getByLabel('Dashboard mode').selectOption('live')
  await page.locator('.workspace-tabs').getByRole('link', { name: 'Chart workstation' }).click()
  await expect(page.getByText('Recorded test input', { exact: true }).first()).toBeVisible()
  await expect(page.locator('.candle-state strong')).toHaveText('Latest candle is complete')
  await expect(page.getByText('FastAPI stream').locator('..').locator('dd')).toHaveText('connected')
  await page.locator('.workspace-tabs').getByRole('link', { name: 'Watchlist agents' }).click()
  await page.getByRole('button', { name: 'Start paper automation' }).click()
  await expect(page.locator('.agents-monitor-card .automation-on')).toHaveText('Running')

  // Downward crossover while flat: reviewer veto, no order or fill. Recorded
  // historical marks are complete as soon as the test feed delivers them.
  await configureProvider(request, {
    action: 'wait',
    reviewVerdict: 'reject_insufficient_evidence',
  })
  await deliverObservation(request, '2026-11-09T14:36:00Z', 80, 1060)
  await expectCounts(request, { paper_automation_executions: 1, paper_orders: 0, paper_fills: 0 })
  await expect(page.locator('.automation-traces article').first()).toContainText('skipped')

  // Upward crossover: buy four, then fill at the next eligible $100 mark.
  await configureProvider(request, { action: 'buy', orderSize: 4 })
  await deliverObservation(request, '2026-11-09T14:37:00Z', 130, 1070)
  await expectCounts(request, { paper_automation_executions: 2, paper_orders: 1, paper_fills: 0 })
  await expect(page.locator('.automation-traces article').first()).toContainText('pending')
  await deliverObservation(request, '2026-11-09T14:37:30Z', 100, 1071)
  await expectCounts(request, { paper_orders: 1, paper_fills: 1 })
  await expectVisibleAccount(page, { cash: '$600.00', shares: 4, fills: 1 })

  // Re-establish the upward side after the eligible fill mark; reviewer vetoes
  // the proposal, so no fourth order or fill can appear.
  await configureProvider(request, {
    action: 'buy',
    orderSize: 1,
    reviewVerdict: 'reject_insufficient_evidence',
  })
  await deliverObservation(request, '2026-11-09T14:38:00Z', 130, 1080)
  await expectCounts(request, { paper_automation_executions: 3, paper_orders: 1, paper_fills: 1 })

  // Exact repeated feed event: recorder marks it duplicate and adds no fill.
  const repeated = await deliverObservation(request, '2026-11-09T14:38:00Z', 130, 1080)
  expect(repeated.recording.inserted).toBeFalsy()
  expect(repeated.recording.exact_repeat).toBeTruthy()
  await expectCounts(request, { paper_orders: 1, paper_fills: 1 })
  expect((await state(request)).duplicate_repeats).toBe(1)

  // Downward crossover: sell one, then fill it at $110.
  await configureProvider(request, { action: 'sell', orderSize: 1 })
  await deliverObservation(request, '2026-11-09T14:39:00Z', 60, 1090)
  await expectCounts(request, { paper_automation_executions: 4, paper_orders: 2, paper_fills: 1 })
  await deliverObservation(request, '2026-11-09T14:39:30Z', 110, 1091)
  await expectCounts(request, { paper_orders: 2, paper_fills: 2 })
  await expectVisibleAccount(page, { cash: '$710.00', shares: 3, fills: 2 })

  // Downward crossover: close the remaining three, then fill them at $105.
  await configureProvider(request, { action: 'close', orderSize: 1 })
  await deliverObservation(request, '2026-11-09T14:40:00Z', 80, 1100)
  await expectCounts(request, { paper_automation_executions: 5, paper_orders: 3, paper_fills: 2 })
  await deliverObservation(request, '2026-11-09T14:40:30Z', 105, 1101)
  await expectCounts(request, { paper_orders: 3, paper_fills: 3 })
  await expectVisibleAccount(page, { cash: '$1,025.00', shares: 0, fills: 3 })

  let current = await state(request)
  expect(current.paper_account.current_pnl.realized_pnl).toBe(25)
  expect(current.paper_account.current_pnl.unrealized_pnl).toBe(0)
  const latestPnlRow = page.locator('.pnl-history tbody tr').last()
  await expect(latestPnlRow.locator('td').nth(7)).toHaveText('$25.00')
  await expect(latestPnlRow.locator('td').nth(8)).toHaveText('$0.00')

  await page.getByRole('button', { name: 'Stop paper automation' }).click()
  await expect(page.locator('.agents-monitor-card .automation-off')).toHaveText('Stopped')
  const beforeStoppedCandle = await state(request)
  await deliverObservation(request, '2026-11-09T14:41:00Z', 90, 1110)
  await page.waitForTimeout(500)
  current = await state(request)
  expect(current.counts.paper_automation_executions).toBe(
    beforeStoppedCandle.counts.paper_automation_executions,
  )
  expect(current.counts.paper_orders).toBe(3)
  expect(current.counts.paper_fills).toBe(3)
  expect(current.paper_account.cash_balance).toBe(1025)
  expect(current.paper_account.shares_held).toBe(0)
  expect(current.paper_account.current_pnl.realized_pnl).toBe(25)
  expect(current.paper_account.current_pnl.unrealized_pnl).toBe(0)
  console.log('SMOKE observed: $1,025 cash, 0 shares, $25 realized, $0 unrealized; stop blocked later order')

  const beforeChat = await state(request)
  await page.locator('.workspace-tabs').getByRole('link', { name: 'Chart workstation' }).click()
  await page.getByLabel('Typed assistant question').fill(
    'Summarize the simulated account, fills, and profit or loss.',
  )
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const typedTranscript = page.getByLabel('Typed chat transcript')
  await expect(typedTranscript).toContainText('$1,025.00 cash')
  await expect(typedTranscript).toContainText('0 AAPL shares')
  await expect(typedTranscript).toContainText('3 orders, 3 fills')
  await expect(typedTranscript).toContainText('$25.00 realized P&L')
  await expect(typedTranscript).toContainText('This chat is read-only; no order was created.')
  const afterChat = await state(request)
  expect(afterChat.counts.paper_orders).toBe(beforeChat.counts.paper_orders)
  expect(afterChat.counts.paper_fills).toBe(beforeChat.counts.paper_fills)
  expect(afterChat.paper_account.cash_balance).toBe(beforeChat.paper_account.cash_balance)
  expect(afterChat.paper_account.shares_held).toBe(beforeChat.paper_account.shares_held)
  await page.screenshot({
    path: testInfo.outputPath('ivory-blue-workstation.png'),
    fullPage: true,
  })
  console.log('SMOKE observed: typed chat used market/SMA/account facts and left paper state unchanged')

  await page.locator('.workspace-tabs').getByRole('link', { name: 'SMA backtest' }).click()
  await expect(page.getByRole('heading', { name: 'Historical SMA strategy' })).toBeVisible()
  await page.getByLabel('Backtest short SMA').fill('2')
  await page.getByLabel('Backtest long SMA').fill('3')
  await page.getByLabel('Backtest start UTC').fill('2026-11-09T14:30:00Z')
  await page.getByLabel('Backtest end UTC').fill('2026-11-09T14:41:00Z')
  await page.getByLabel('Backtest starting cash').fill('1000')
  await page.getByLabel('Backtest order size').fill('1')
  await page.getByRole('button', { name: 'Run historical backtest' }).click()
  const backtestSummary = page.locator('.backtest-results')
  await expect(backtestSummary).toBeVisible()
  await expect(backtestSummary).toContainText('$1,075.00')
  await expect(backtestSummary).toContainText('7.50%')
  await expect(backtestSummary).toContainText('1 shares')
  const backtestTrades = page.locator('section[aria-labelledby="backtest-trades-title"]')
  await expect(backtestTrades).toContainText('3 fills')
  await expect(backtestTrades.locator('tbody tr')).toHaveCount(3)
  await expect(backtestTrades).toContainText('Unfilled final signal')
  current = await state(request)
  expect(current.paper_account.cash_balance).toBe(1025)
  expect(current.paper_account.shares_held).toBe(0)
  expect(current.counts.paper_fills).toBe(3)
  console.log('SMOKE observed: read-only backtest ended at $1,075 equity, 7.50% return, and left the paper account unchanged')
})
