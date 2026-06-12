import { useMemo } from 'react'
import Echart from './Echart.jsx'

function calcMA(closes, n) {
  return closes.map((_, i) =>
    i < n - 1 ? null : +(closes.slice(i - n + 1, i + 1).reduce((a, b) => a + b, 0) / n).toFixed(2))
}

export default function MarketTab({ bars, financial, news }) {
  const option = useMemo(() => {
    if (!bars?.bars?.length) return null
    const dates = bars.bars.map((b) => b.date)
    const k = bars.bars.map((b) => [b.open, b.close, b.low, b.high])
    const closes = bars.bars.map((b) => b.close)
    const vols = bars.bars.map((b, i) => ({
      value: b.volume,
      itemStyle: { color: b.close >= b.open ? '#f8514966' : '#3fb95066' },
    }))
    return {
      animation: false,
      tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
      legend: { data: ['K线', 'MA5', 'MA20', 'MA60'], top: 0 },
      grid: [
        { left: 60, right: 20, top: 30, height: '58%' },
        { left: 60, right: 20, top: '76%', height: '16%' },
      ],
      xAxis: [
        { type: 'category', data: dates, gridIndex: 0 },
        { type: 'category', data: dates, gridIndex: 1, axisLabel: { show: false } },
      ],
      yAxis: [
        { scale: true, gridIndex: 0 },
        { gridIndex: 1, axisLabel: { show: false }, splitLine: { show: false } },
      ],
      dataZoom: [
        { type: 'inside', xAxisIndex: [0, 1], start: 60, end: 100 },
        { type: 'slider', xAxisIndex: [0, 1], bottom: 0, height: 18 },
      ],
      series: [
        {
          name: 'K线', type: 'candlestick', data: k,
          itemStyle: { color: '#f85149', color0: '#3fb950', borderColor: '#f85149', borderColor0: '#3fb950' },
        },
        { name: 'MA5', type: 'line', data: calcMA(closes, 5), showSymbol: false, lineStyle: { width: 1 } },
        { name: 'MA20', type: 'line', data: calcMA(closes, 20), showSymbol: false, lineStyle: { width: 1 } },
        { name: 'MA60', type: 'line', data: calcMA(closes, 60), showSymbol: false, lineStyle: { width: 1 } },
        { name: '成交量', type: 'bar', data: vols, xAxisIndex: 1, yAxisIndex: 1 },
      ],
    }
  }, [bars])

  const val = financial?.valuation
  const fin = financial?.financials?.at(-1)

  return (
    <>
      <div className="panel">
        <h2>{bars?.name}（{bars?.symbol}）前复权日K</h2>
        {option ? <Echart option={option} /> : <div className="empty">暂无行情数据</div>}
      </div>
      <div className="row">
        <div className="panel">
          <h2>估值与财务快照</h2>
          {val || fin ? (
            <div className="metrics-grid">
              {val?.pe_ttm != null && <div className="metric"><div className="label">PE(TTM)</div><div className="value">{val.pe_ttm.toFixed(2)}</div></div>}
              {val?.pb != null && <div className="metric"><div className="label">PB</div><div className="value">{val.pb.toFixed(2)}</div></div>}
              {val?.ps_ttm != null && <div className="metric"><div className="label">市销率</div><div className="value">{val.ps_ttm.toFixed(2)}</div></div>}
              {val?.total_mv != null && <div className="metric"><div className="label">总市值(亿)</div><div className="value">{val.total_mv.toFixed(0)}</div></div>}
              {fin?.roe != null && <div className="metric"><div className="label">ROE%</div><div className="value">{fin.roe}</div></div>}
              {fin?.revenue_growth != null && <div className="metric"><div className="label">营收增速%</div><div className="value">{fin.revenue_growth}</div></div>}
              {fin?.profit_growth != null && <div className="metric"><div className="label">利润增速%</div><div className="value">{fin.profit_growth}</div></div>}
            </div>
          ) : <div className="empty">财务数据缺失（数据源可能暂不可用）</div>}
        </div>
        <div className="panel">
          <h2>最新个股新闻</h2>
          <div className="news-list">
            {(news?.news || []).slice(0, 30).map((n, i) => (
              <div className="item" key={i}>
                <span className="time">{n.publish_time}</span>
                <a href={n.url} target="_blank" rel="noreferrer" style={{ color: 'inherit' }}>{n.title}</a>
              </div>
            ))}
            {!news?.news?.length && <div className="empty">暂无新闻</div>}
          </div>
        </div>
      </div>
    </>
  )
}
