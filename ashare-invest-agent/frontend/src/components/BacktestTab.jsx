import { useEffect, useMemo, useState } from 'react'
import Echart from './Echart.jsx'
import { api } from '../api.js'

const fmtPct = (v) => (v == null ? '—' : `${(v * 100).toFixed(2)}%`)

export default function BacktestTab({ symbol }) {
  const [strategies, setStrategies] = useState({})
  const [strategy, setStrategy] = useState('dual_ma')
  const [params, setParams] = useState({})
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [cash, setCash] = useState(1000000)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [suggesting, setSuggesting] = useState(false)
  const [suggestReason, setSuggestReason] = useState('')

  useEffect(() => { api.strategies().then(setStrategies).catch(() => {}) }, [])

  const spec = strategies[strategy]

  const run = async () => {
    setRunning(true); setError(''); setResult(null)
    try {
      const clean = {}
      for (const [k, v] of Object.entries(params)) if (v !== '' && v != null) clean[k] = +v
      setResult(await api.backtest({
        symbol, strategy, params: clean,
        start: start || null, end: end || null, cash: +cash,
      }))
    } catch (e) {
      setError(String(e.message || e))
    } finally {
      setRunning(false)
    }
  }

  const suggest = async () => {
    setSuggesting(true); setError(''); setSuggestReason('')
    try {
      const s = await api.suggest(symbol)
      setStrategy(s.strategy)
      setParams(s.params || {})
      setSuggestReason(`${s.reason || ''}${s.mock ? '（MOCK 模式，建议无参考价值）' : ''}`)
    } catch (e) {
      setError(String(e.message || e))
    } finally {
      setSuggesting(false)
    }
  }

  const option = useMemo(() => {
    if (!result?.equity?.length) return null
    return {
      animation: false,
      tooltip: { trigger: 'axis' },
      legend: { data: ['策略净值', '沪深300'], top: 0 },
      grid: { left: 70, right: 20, top: 30, bottom: 40 },
      xAxis: { type: 'category', data: result.equity.map((e) => e.date) },
      yAxis: { type: 'value', scale: true },
      series: [
        { name: '策略净值', type: 'line', showSymbol: false,
          data: result.equity.map((e) => e.value), lineStyle: { color: '#58a6ff', width: 2 } },
        { name: '沪深300', type: 'line', showSymbol: false,
          data: result.equity.map((e) => e.benchmark), lineStyle: { color: '#8b949e', width: 1.5, type: 'dashed' } },
      ],
    }
  }, [result])

  const m = result?.metrics
  return (
    <>
      <div className="panel">
        <h2>A股规则回测（T+1 · 一字板不可成交 · 最小100股 · 佣金万2.5 + 卖出印花税千0.5）</h2>
        <div className="form-grid">
          <div>
            <label>策略模板</label>
            <select value={strategy} onChange={(e) => { setStrategy(e.target.value); setParams({}) }}>
              {Object.entries(strategies).map(([k, v]) => (
                <option key={k} value={k}>{v.label}{v.needs_sentiment ? '（需情绪因子）' : ''}</option>
              ))}
            </select>
          </div>
          {spec && Object.entries(spec.param_space).map(([p, ps]) => (
            <div key={p}>
              <label>{p}（{ps.min} ~ {ps.max}）</label>
              <input type="number" step={ps.type === 'int' ? 1 : 0.01} value={params[p] ?? ''}
                placeholder="默认值" onChange={(e) => setParams({ ...params, [p]: e.target.value })} />
            </div>
          ))}
          <div><label>开始日期</label><input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></div>
          <div><label>结束日期</label><input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></div>
          <div><label>初始资金</label><input type="number" value={cash} onChange={(e) => setCash(e.target.value)} /></div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button onClick={run} disabled={running}>{running ? '回测中…' : '运行回测'}</button>
          <button className="secondary" onClick={suggest} disabled={suggesting}>
            {suggesting ? '思考中…' : 'LLM 推荐策略与参数'}
          </button>
        </div>
        {suggestReason && <div className="hint">LLM 建议理由：{suggestReason}</div>}
        {error && <div className="error-box" style={{ marginTop: 12 }}>{error}</div>}
      </div>

      {m && (
        <div className="panel">
          <h2>{result.label} · {result.symbol} · {result.start} ~ {result.end}</h2>
          <div className="metrics-grid" style={{ marginBottom: 14 }}>
            <div className="metric"><div className="label">总收益</div>
              <div className={`value ${m.total_return >= 0 ? 'pos' : 'neg'}`}>{fmtPct(m.total_return)}</div></div>
            <div className="metric"><div className="label">年化收益</div>
              <div className={`value ${m.annual_return >= 0 ? 'pos' : 'neg'}`}>{fmtPct(m.annual_return)}</div></div>
            <div className="metric"><div className="label">夏普比率</div><div className="value">{m.sharpe ?? '—'}</div></div>
            <div className="metric"><div className="label">最大回撤</div>
              <div className="value neg">{fmtPct(m.max_drawdown)}</div></div>
            <div className="metric"><div className="label">交易次数</div><div className="value">{m.n_trades}</div></div>
            <div className="metric"><div className="label">胜率</div>
              <div className="value">{m.win_rate != null ? fmtPct(m.win_rate) : '—'}</div></div>
            <div className="metric"><div className="label">沪深300同期</div>
              <div className="value">{fmtPct(m.benchmark_return)}</div></div>
            <div className="metric"><div className="label">超额收益</div>
              <div className={`value ${m.excess_return >= 0 ? 'pos' : 'neg'}`}>{fmtPct(m.excess_return)}</div></div>
          </div>
          {option && <Echart option={option} />}
          <div className="hint">回测结果基于历史数据，不代表未来表现，仅供研究学习。</div>
        </div>
      )}
    </>
  )
}
