import { useEffect, useState } from 'react'
import { api } from './api.js'
import MarketTab from './components/MarketTab.jsx'
import ReportTab from './components/ReportTab.jsx'
import SentimentTab from './components/SentimentTab.jsx'
import BacktestTab from './components/BacktestTab.jsx'

const TABS = [
  { key: 'market', label: '行情与基本面' },
  { key: 'report', label: 'AI 研报' },
  { key: 'sentiment', label: '情绪因子' },
  { key: 'backtest', label: '策略回测' },
]

export default function App() {
  const [input, setInput] = useState('600519')
  const [symbol, setSymbol] = useState('600519')
  const [tab, setTab] = useState('market')
  const [health, setHealth] = useState(null)
  const [bars, setBars] = useState(null)
  const [financial, setFinancial] = useState(null)
  const [news, setNews] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { api.health().then(setHealth).catch(() => {}) }, [])

  useEffect(() => {
    let alive = true
    setLoading(true); setError(''); setBars(null); setFinancial(null); setNews(null)
    api.bars(symbol)
      .then((d) => alive && setBars(d))
      .catch((e) => alive && setError(String(e.message || e)))
      .finally(() => alive && setLoading(false))
    api.financial(symbol).then((d) => alive && setFinancial(d)).catch(() => {})
    api.news(symbol).then((d) => alive && setNews(d)).catch(() => {})
    return () => { alive = false }
  }, [symbol])

  const search = () => {
    const code = input.trim()
    if (/^\d{6}$/.test(code)) setSymbol(code)
    else setError('请输入6位A股代码，如 600519 / 000858 / 300750')
  }

  return (
    <div className="app">
      <div className="header">
        <h1>A股投研 Agent</h1>
        <div className="search-bar">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && search()}
            placeholder="6位股票代码，如 600519"
          />
          <button onClick={search} disabled={loading}>{loading ? '加载中…' : '查询'}</button>
        </div>
        {health?.llm_mock && (
          <span className="mock-badge">LLM 未配置密钥 · MOCK 模式（仅流水线联调）</span>
        )}
        <span className="disclaimer">仅供研究学习，不构成投资建议</span>
      </div>

      {error && <div className="error-box">{error}</div>}

      <div className="tabs">
        {TABS.map((t) => (
          <button key={t.key} className={tab === t.key ? 'active' : ''} onClick={() => setTab(t.key)}>
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'market' && <MarketTab bars={bars} financial={financial} news={news} />}
      {tab === 'report' && <ReportTab symbol={symbol} />}
      {tab === 'sentiment' && <SentimentTab symbol={symbol} />}
      {tab === 'backtest' && <BacktestTab symbol={symbol} />}
    </div>
  )
}
