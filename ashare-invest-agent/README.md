# ashare-invest-agent · A股投研 Agent

借鉴 [TradingAgents](https://github.com/tauricresearch/tradingagents) 多 Agent 辩论架构思想的精简自建项目：
AkShare 免费数据层 + LLM 多角色价值投资研报 + 新闻情绪因子 + backtrader A股规则回测，FastAPI + React Web 界面。

> **本项目仅供研究学习，所有研报与回测结果不构成投资建议，不接实盘下单。**

## 功能

- **数据层**：AkShare 日线行情（前复权）/财务指标/个股新闻/沪深300基准，SQLite 本地缓存，主备接口 fallback，失败显式报错不静默
- **AI 研报**：基本面/技术面/情绪/政策 4 位分析师 → 多头/空头研究员一轮辩论 → 研究经理汇总为结构化中文研报（评级/目标区间/核心逻辑/风险提示/置信度），SSE 流式进度，历史研报入库可检索
- **情绪因子**：个股新闻 → LLM 批量打分（-100~+100 含理由）→ 日频因子入库；回测侧严格 T-1 可观测对齐（无未来函数）
- **回测引擎**：backtrader + A股规则（T+1、一字涨跌停不可成交、最小100股、佣金万2.5+卖出印花税千0.5、最低佣金5元）；策略模板：双均线 / 动量 / 情绪门控双均线 / 情绪增强动量；LLM 仅能"从模板白名单中选择+生成范围内参数"，不执行任意代码；绩效对比沪深300
- **Web 界面**：K线图（ECharts）、研报卡片、回测配置与净值曲线、情绪因子时序

## 快速开始

### 1. 后端

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env   # 填入你的 LLM_BASE_URL / LLM_MODEL / LLM_API_KEY
python api/main.py           # 或 uvicorn api.main:app --host 0.0.0.0 --port 8000
```

不配置 `LLM_API_KEY` 时自动进入 **MOCK 模式**：数据/回测功能正常，研报与情绪打分返回明确标注的模拟内容（仅用于流水线联调，无分析价值）。

### 2. 前端

```bash
cd frontend
npm install
npm run dev        # 开发模式 http://localhost:5173（已配置 /api 代理到 8000）
# 或生产构建后由 FastAPI 直接托管：
npm run build      # 之后访问 http://localhost:8000
```

### 3. 命令行端到端（可选）

```bash
cd backend
python e2e_check.py 600519   # 数据→情绪→研报→回测 全流程实跑并打印验证结果
```

## 项目结构

```
backend/
  config.py            # .env 配置加载
  db.py                # SQLite 存储层（行情/新闻/财务/因子/研报/回测）
  data/akshare_adapter.py   # AkShare 适配器（主备 fallback + 缓存）
  llm/client.py        # OpenAI 兼容统一客户端（重试/JSON输出/mock）
  agents/context.py    # 各分析师数据上下文装配
  agents/pipeline.py   # 多角色研报流水线（SSE 进度）
  sentiment/factor.py  # 情绪因子流水线（T-1 可观测约束）
  backtest/strategies.py    # A股策略模板 + 参数白名单校验
  backtest/engine.py   # 回测引擎 + 绩效 + LLM 策略推荐
  api/main.py          # FastAPI 入口
frontend/              # React + Vite + ECharts
```

## 主要 API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/stock/{symbol}/bars` | 前复权日K |
| GET | `/api/stock/{symbol}/financial` | 财务/估值快照 |
| GET | `/api/stock/{symbol}/news` | 个股新闻 |
| POST | `/api/report/{symbol}` | 生成研报（SSE 流式） |
| GET | `/api/reports?symbol=` | 历史研报列表 |
| POST | `/api/sentiment/build/{symbol}` | 抓新闻并计算情绪因子 |
| GET | `/api/sentiment/{symbol}` | 情绪因子时序 |
| GET | `/api/strategies` | 策略模板与参数空间 |
| POST | `/api/backtest` | 运行回测 |
| POST | `/api/strategy/suggest/{symbol}` | LLM 推荐策略与参数（白名单内） |

## 已知限制

- AkShare 依赖东财/新浪等页面接口，可能随时失效；已做主备 fallback，全部失败时显式报错
- 价值轮动（多标的）策略暂未实现，列为后续扩展
- 情绪打分质量依赖所配 LLM，建议先小样本（单只股票）实测合理性再批量使用
- 涨跌停判定基于"一字板"近似（开盘即封板且全天未开板），未模拟盘中打开涨停的部分成交
