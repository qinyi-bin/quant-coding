import { useEffect, useState } from 'react'
import { marked } from 'marked'
import { api, generateReportSSE } from '../api.js'

function Markdown({ text }) {
  return <div className="report-md" dangerouslySetInnerHTML={{ __html: marked.parse(text || '') }} />
}

export default function ReportTab({ symbol }) {
  const [running, setRunning] = useState(false)
  const [log, setLog] = useState([])
  const [report, setReport] = useState(null)
  const [detail, setDetail] = useState(null)
  const [history, setHistory] = useState([])
  const [error, setError] = useState('')

  const loadHistory = () => {
    api.reports(symbol).then(setHistory).catch(() => setHistory([]))
  }
  useEffect(() => { setReport(null); setDetail(null); setLog([]); loadHistory() }, [symbol])

  const run = async () => {
    setRunning(true); setLog([]); setReport(null); setDetail(null); setError('')
    try {
      await generateReportSSE(symbol, (ev) => {
        if (ev.type === 'stage') setLog((l) => [...l, { cls: 'stage', text: ev.message }])
        else if (ev.type === 'warn') setLog((l) => [...l, { cls: 'warn', text: `⚠ ${ev.message}` }])
        else if (ev.type === 'analyst' || ev.type === 'debate') {
          setLog((l) => [...l, { cls: '', text: `${ev.role} 完成` }])
        } else if (ev.type === 'error') {
          setError(ev.message)
        } else if (ev.type === 'done') {
          setReport(ev)
          api.report(ev.report_id).then(setDetail).catch(() => {})
          loadHistory()
        }
      })
    } catch (e) {
      setError(String(e.message || e))
    } finally {
      setRunning(false)
    }
  }

  const openHistory = (id) => {
    api.report(id).then((d) => {
      setDetail(d)
      setReport({
        report: { rating: d.rating, target_low: d.target_low, target_high: d.target_high,
                  confidence: d.confidence, summary_md: d.content_md,
                  core_logic: d.payload?.final?.core_logic || [], risks: d.payload?.final?.risks || [] },
        name: d.name, symbol: d.symbol, mock: d.llm_model === 'mock',
      })
    }).catch((e) => setError(String(e.message || e)))
  }

  const r = report?.report
  return (
    <>
      <div className="panel">
        <h2>多角色研报生成（基本面/技术面/情绪/政策 → 多空辩论 → 研究经理）</h2>
        <button onClick={run} disabled={running}>{running ? '生成中…' : `生成 ${symbol} 研报`}</button>
        {error && <div className="error-box" style={{ marginTop: 12 }}>{error}</div>}
        {log.length > 0 && (
          <div className="progress-log" style={{ marginTop: 12 }}>
            {log.map((l, i) => <div key={i} className={l.cls}>{l.text}</div>)}
          </div>
        )}
      </div>

      {r && (
        <div className="panel">
          <h2>
            {report.name}（{report.symbol}）研报
            {report.mock && <span className="mock-badge" style={{ marginLeft: 8 }}>MOCK模拟输出</span>}
          </h2>
          <div className="metrics-grid" style={{ marginBottom: 14 }}>
            <div className="metric"><div className="label">评级</div>
              <div className="value"><span className={`rating-badge rating-${r.rating}`}>{r.rating || '—'}</span></div></div>
            <div className="metric"><div className="label">目标区间</div>
              <div className="value">{r.target_low != null ? `${r.target_low} ~ ${r.target_high}` : '—'}</div></div>
            <div className="metric"><div className="label">置信度</div>
              <div className="value">{r.confidence != null ? `${(r.confidence * 100).toFixed(0)}%` : '—'}</div></div>
          </div>
          {!!r.core_logic?.length && (
            <>
              <h2>核心逻辑</h2>
              <div className="tag-list" style={{ marginBottom: 12 }}>
                {r.core_logic.map((c, i) => <div className="item" key={i}>{i + 1}. {c}</div>)}
              </div>
            </>
          )}
          {!!r.risks?.length && (
            <>
              <h2>风险提示</h2>
              <div className="tag-list" style={{ marginBottom: 12 }}>
                {r.risks.map((c, i) => <div className="item" key={i} style={{ color: 'var(--gold)' }}>⚠ {c}</div>)}
              </div>
            </>
          )}
          <Markdown text={r.summary_md} />
          {detail?.payload && (
            <details className="debate">
              <summary>查看分析师观点与多空辩论原文</summary>
              {Object.entries(detail.payload.analysts || {}).map(([k, v]) => (
                <Markdown key={k} text={`**[分析师 ${k}]**\n\n${v}`} />
              ))}
              <Markdown text={`**[多头研究员]**\n\n${detail.payload.bull || ''}`} />
              <Markdown text={`**[空头研究员]**\n\n${detail.payload.bear || ''}`} />
            </details>
          )}
        </div>
      )}

      <div className="panel">
        <h2>历史研报</h2>
        {history.length ? (
          <div className="tag-list">
            {history.map((h) => (
              <div className="item" key={h.id} style={{ cursor: 'pointer' }} onClick={() => openHistory(h.id)}>
                #{h.id} {h.created_at} · {h.name}（{h.symbol}）· 评级 {h.rating || '—'} · 模型 {h.llm_model}
              </div>
            ))}
          </div>
        ) : <div className="empty">暂无历史研报</div>}
        <div className="hint">提示：本系统输出仅供研究学习，不构成投资建议。</div>
      </div>
    </>
  )
}
