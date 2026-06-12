async function handle(resp) {
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`
    try {
      const j = await resp.json()
      msg += `: ${j.detail || JSON.stringify(j)}`
    } catch { /* 保留状态码信息 */ }
    throw new Error(msg)
  }
  return resp.json()
}

export const api = {
  health: () => fetch('/api/health').then(handle),
  bars: (symbol) => fetch(`/api/stock/${symbol}/bars`).then(handle),
  financial: (symbol) => fetch(`/api/stock/${symbol}/financial`).then(handle),
  news: (symbol) => fetch(`/api/stock/${symbol}/news`).then(handle),
  reports: (symbol) => fetch(`/api/reports?symbol=${symbol}`).then(handle),
  report: (id) => fetch(`/api/reports/${id}`).then(handle),
  sentimentBuild: (symbol) => fetch(`/api/sentiment/build/${symbol}`, { method: 'POST' }).then(handle),
  sentiment: (symbol) => fetch(`/api/sentiment/${symbol}`).then(handle),
  strategies: () => fetch('/api/strategies').then(handle),
  backtest: (body) => fetch('/api/backtest', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(handle),
  suggest: (symbol) => fetch(`/api/strategy/suggest/${symbol}`, { method: 'POST' }).then(handle),
}

/** POST SSE：fetch 流式解析（EventSource 不支持 POST） */
export async function generateReportSSE(symbol, onEvent) {
  const resp = await fetch(`/api/report/${symbol}`, { method: 'POST' })
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop()
    for (const part of parts) {
      const line = part.trim()
      if (line.startsWith('data: ')) {
        try { onEvent(JSON.parse(line.slice(6))) } catch { /* 跳过坏帧 */ }
      }
    }
  }
}
