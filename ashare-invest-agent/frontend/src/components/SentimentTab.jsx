import { useEffect, useMemo, useState } from 'react'
import Echart from './Echart.jsx'
import { api } from '../api.js'

export default function SentimentTab({ symbol }) {
  const [series, setSeries] = useState([])
  const [details, setDetails] = useState([])
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')
  const [buildInfo, setBuildInfo] = useState(null)

  const load = () => {
    api.sentiment(symbol)
      .then((d) => { setSeries(d.series || []); setDetails(d.details || []) })
      .catch((e) => setError(String(e.message || e)))
  }
  useEffect(() => { setSeries([]); setDetails([]); setBuildInfo(null); setError(''); load() }, [symbol])

  const build = async () => {
    setBuilding(true); setError('')
    try {
      const info = await api.sentimentBuild(symbol)
      setBuildInfo(info)
      load()
    } catch (e) {
      setError(String(e.message || e))
    } finally {
      setBuilding(false)
    }
  }

  const option = useMemo(() => {
    if (!series.length) return null
    return {
      animation: false,
      tooltip: { trigger: 'axis' },
      grid: { left: 50, right: 50, top: 30, bottom: 40 },
      xAxis: { type: 'category', data: series.map((s) => s.date) },
      yAxis: [
        { type: 'value', min: -100, max: 100, name: '情绪分' },
        { type: 'value', name: '新闻条数', splitLine: { show: false } },
      ],
      series: [
        {
          name: '情绪分', type: 'bar',
          data: series.map((s) => ({
            value: s.score,
            itemStyle: { color: s.score >= 0 ? '#f85149' : '#3fb950' },
          })),
        },
        {
          name: '新闻条数', type: 'line', yAxisIndex: 1, showSymbol: false,
          data: series.map((s) => s.n_news), lineStyle: { color: '#58a6ff', width: 1 },
        },
      ],
    }
  }, [series])

  return (
    <>
      <div className="panel">
        <h2>新闻情绪因子（LLM 打分 -100 ~ +100，按发布日聚合）</h2>
        <button onClick={build} disabled={building}>
          {building ? '打分中…' : `抓取新闻并计算 ${symbol} 情绪因子`}
        </button>
        {buildInfo && (
          <div className="hint">
            本次新打分 {buildInfo.new_scored_news} 条新闻 / 新增 {buildInfo.new_days} 天，累计 {buildInfo.total_days} 天
            {buildInfo.mock && '（MOCK 模式，分值恒为 0，仅验证流水线）'}
          </div>
        )}
        {error && <div className="error-box" style={{ marginTop: 12 }}>{error}</div>}
      </div>
      <div className="panel">
        <h2>日频情绪时序</h2>
        {option ? <Echart option={option} className="chart small" />
                : <div className="empty">暂无因子数据，请先点击上方按钮计算</div>}
        <div className="hint">回测使用时严格按 T-1 可观测对齐：T 日信号只看 T-1 日及之前的新闻情绪（无未来函数）。</div>
      </div>
      {!!details.length && (
        <div className="panel">
          <h2>最近打分明细</h2>
          <div className="news-list">
            {details.map((d, i) => {
              let items = []
              try { items = JSON.parse(d.details) } catch { /* 忽略 */ }
              return (
                <div className="item" key={i}>
                  <strong>{d.date}</strong>
                  {items.map((it, j) => (
                    <div key={j} style={{ paddingLeft: 12, color: 'var(--text-dim)' }}>
                      [{it.score > 0 ? '+' : ''}{it.score}] {it.title} — {it.reason}
                    </div>
                  ))}
                </div>
              )
            })}
          </div>
        </div>
      )}
    </>
  )
}
