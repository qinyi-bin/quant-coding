# 技术方案初稿：FinResearcher-Qwen

## 1. 作品定位

**作品名**：FinResearcher-Qwen：面向金融工程的可验证假设生成与回测验证 AI Scientist  
**参赛题号**：XH-202619  
**学科方向**：金融工程、金融科技、量化投资、风险管理  
**核心目标**：基于 Qwen / 阿里云百炼构建多智能体系统，从金融文献、行情、财务、新闻和公告中自动发现知识缺口，生成可证伪研究假设，并输出可复现实验计划与初步验证结果。

重要边界：

- 本系统只用于科研假设生成与教学演示，不输出实盘交易建议。
- 所有数值结论必须来自真实数据或明确标注为未验证假设。
- 回测特征必须满足可观测时点约束，严禁未来函数。

## 2. 推荐研究问题

### 2.1 主问题

当前金融工程中的因子研究存在三类痛点：

1. 因子“动物园”庞大，人工筛选和解释成本高。
2. 文本信息、市场微观结构和传统量价财务因子的交互关系复杂。
3. 很多投研系统能生成结论，但不能自动给出可复现、可证伪的科研计划。

因此，本作品聚焦：

> **如何让 AI Scientist 自动生成并验证 A 股市场中的金融工程研究假设，尤其是文本情绪冲击对动量、反转、波动率和风险溢价因子的影响？**

### 2.2 首个真实案例

**待验证假设 H1**：

> 在 A 股市场中，当上市公司新闻/公告文本情绪出现显著正向冲击时，过去 20 个交易日的动量因子对未来 5 个交易日收益的预测能力增强；当文本情绪出现显著负向冲击时，短期反转效应更明显。

该假设具备可证伪性：如果加入文本情绪交互项后，因子 IC、分组收益、风险调整收益或预测模型表现未显著改善，则假设被否定或需要修正。

## 3. 系统架构

### 3.1 多智能体分工

| 智能体 | 输入 | 输出 | 评分价值 |
| --- | --- | --- | --- |
| 研究问题解析 Agent | 用户问题、学科方向、候选资产池 | 标准化研究问题、变量定义、可观测时点 | 保证问题清晰 |
| 文献挖掘 Agent | 论文摘要、关键词、经典资产定价文献 | 已知事实、争议点、知识缺口 | 科学价值 |
| 数据审计 Agent | 行情、财务、新闻、公告、指数基准 | 数据字典、缺失率、异常值、时点约束 | 可复现性 |
| 假设生成 Agent | 文献事实、数据概览、领域规则 | 候选假设列表 | 创新性 |
| 方法设计 Agent | 候选假设 | 因子公式、计量模型、机器学习模型、基线 | 技术深度 |
| 反方审稿 Agent | 假设与方法 | 漏洞、未来函数风险、替代解释、稳健性建议 | 自洽性 |
| 实验执行 Agent | 已确认实验计划 | 回测、统计检验、图表、日志 | 落地验证 |
| 研究计划写作 Agent | 全部中间产物 | 标准化《科学假设与研究计划》 | 交付规范 |

### 3.2 推荐技术栈

- **大模型**：Qwen 系列，经阿里云百炼 API 调用；本地可选 Qwen 开源模型用于脱敏测试。
- **智能体框架**：轻量 Python 工作流优先；必要时接入 OpenClaw / LangGraph / AutoGen。
- **数据层**：
  - 行情与指数：AkShare、Tushare、交易所公开数据、Yahoo Finance 用于国际对照。
  - 文本：上市公司公告、交易所问询函、财经新闻标题、公开研报标题或摘要。
  - 财务：公开财报指标、估值指标、行业分类。
- **建模层**：
  - 传统计量：Fama-MacBeth 回归、面板回归、Newey-West 标准误。
  - 因子评估：IC、Rank IC、分组收益、多空组合、换手率、最大回撤。
  - 机器学习：Lasso、Random Forest、XGBoost、LightGBM、Temporal Fusion / TCN 可作为扩展。
  - 文本表征：Qwen embedding、FinBERT/中文金融情绪词典作为基线。
- **回测层**：复用仓库 `ashare-invest-agent` 中的 A 股规则回测基础，补充横截面因子检验。
- **前端展示**：FastAPI + React，展示假设、证据链、审稿意见、回测曲线和可下载报告。

## 4. 核心流程

```text
用户输入研究方向
  -> 研究问题解析
  -> 文献与事实抽取
  -> 数据可用性审计
  -> 候选假设生成
  -> 反方审稿与迭代
  -> 人在回路选择假设
  -> 实验计划生成
  -> 回测 / 统计检验
  -> 输出《科学假设与研究计划》
```

人在回路至少保留两个节点：

1. 从候选假设中选择要验证的假设。
2. 在正式大样本回测前确认数据源、样本期、交易成本和排除规则。

## 5. 生成结果规范样例

### 5.1 Problem Statement

A 股市场中，传统动量/反转因子常受到市场制度、散户行为和信息披露节奏影响。现有因子研究通常单独使用量价或财务变量，对文本情绪冲击与短周期收益预测之间的交互机制刻画不足，导致因子在不同信息环境下稳定性差。

### 5.2 Rationale

文本情绪反映市场对公司新增信息的即时解释。若正向情绪增强投资者关注并推动资金流入，则短期动量可能被放大；若负向情绪引发过度反应和流动性冲击，则价格可能在短期内出现反转。由此可推导出“情绪状态调节动量/反转因子有效性”的可检验假设。

### 5.3 Technical Details

定义：

- `RET20_{i,t}`：股票 i 在 t 日前 20 个交易日收益。
- `SENT_{i,t}`：t 日前可观测新闻/公告文本情绪得分。
- `R_{i,t+1:t+5}`：未来 5 个交易日收益。

核心回归：

```text
R_{i,t+1:t+5} = alpha
              + beta1 * RET20_{i,t}
              + beta2 * SENT_{i,t}
              + beta3 * RET20_{i,t} * SENT_{i,t}
              + controls
              + industry FE + date FE + epsilon
```

若 `beta3 > 0` 且统计显著，说明正向文本情绪强化动量预测能力；若负向情绪分组中短期反转组合收益显著，则支持反转假设。

### 5.4 Datasets

**Source**：

- 历史日线行情、成交量、复权价格；
- 上市公司公告和新闻标题；
- 财务指标、行业分类、指数成分；
- 交易日历和停复牌信息。

**Target**：

- 股票-日期级文本情绪特征；
- 动量、反转、波动率、流动性等因子；
- 未来 1/5/20 日收益；
- 行业、市值、估值等控制变量。

### 5.5 Paper Title

**Textual Sentiment Shocks and Conditional Momentum in China's A-share Market: An AI Scientist Framework for Hypothesis Generation and Validation**

### 5.6 Paper Abstract

This project develops a Qwen-based AI Scientist for financial engineering research. The system integrates literature mining, market data auditing, hypothesis generation, adversarial review, and backtesting agents to produce verifiable research plans. Using China A-share data, we examine whether firm-level textual sentiment shocks condition the predictive power of short-term momentum and reversal factors. The proposed workflow evaluates hypotheses through factor IC, portfolio sorting, panel regression, and robustness checks under strict observability constraints. The expected contribution is an automated and reproducible pipeline for generating and validating financial research hypotheses rather than producing direct investment recommendations.

### 5.7 Methods

1. 构建股票-日期面板数据。
2. 使用 Qwen 或金融情绪基线模型对新闻/公告进行情绪评分。
3. 生成传统因子：20 日动量、5 日反转、20 日波动率、换手率、市值、估值。
4. 对所有特征执行 T-1 或公告时间可观测对齐。
5. 做横截面 IC 和分组组合测试。
6. 做带行业和日期固定效应的面板回归。
7. 由反方审稿 Agent 检查幸存者偏差、未来函数、数据窥探、交易成本和停牌处理。
8. 输出研究计划和可复现实验日志。

### 5.8 Experiments

**Baselines**：

- 仅动量因子；
- 仅文本情绪因子；
- 动量 + 情绪但无交互项；
- 随机森林 / XGBoost 非线性基线；
- 沪深 300 或中证 500 等权基准。

**Metrics**：

- Rank IC 均值、t 值、ICIR；
- 分组组合多空收益、年化收益、夏普比率、最大回撤；
- 面板回归交互项显著性；
- 预测 MSE / MAE / AUC（若转化为方向分类）；
- 换手率和交易成本后收益。

### 5.9 Results

当前阶段建议在方案文档中以“公式推导 + 小样本试跑截图”呈现。可先验证以下最小闭环：

1. 选取 10 只沪深 300 成分股；
2. 拉取 6 个月行情与新闻标题；
3. 用 Qwen 生成新闻情绪分；
4. 计算 `RET20 * SENT` 交互项；
5. 输出单次面板回归或 Rank IC 表格；
6. 展示反方审稿 Agent 对未来函数和数据质量的检查结果。

说明：本文件未声称已完成真实大样本回测；正式提交前必须运行真实数据并保存日志、图表和 API 调用凭证。

### 5.10 References

以下均为真实文献或公开项目方向，正式提交前需按论文格式补全：

1. Fama, E. F., & French, K. R. (1993). Common risk factors in the returns on stocks and bonds. *Journal of Financial Economics*.
2. Jegadeesh, N., & Titman, S. (1993). Returns to buying winners and selling losers: Implications for stock market efficiency. *Journal of Finance*.
3. Baker, M., & Wurgler, J. (2006). Investor sentiment and the cross-section of stock returns. *Journal of Finance*.
4. Bollen, J., Mao, H., & Zeng, X. (2011). Twitter mood predicts the stock market. *Journal of Computational Science*.
5. Gu, S., Kelly, B., & Xiu, D. (2020). Empirical asset pricing via machine learning. *Review of Financial Studies*.
6. Kelly, B., Pruitt, S., & Su, Y. (2019). Characteristics are covariances: A unified model of risk and return. *Journal of Financial Economics*.
7. Hou, K., Xue, C., & Zhang, L. (2020). Replicating anomalies. *Review of Financial Studies*.
8. Yang, H., Liu, X.-Y., & Wang, C. D. (2023). FinGPT: Open-source financial large language models. arXiv.
9. Lu, C., Lu, C., Lange, R. T., Foerster, J., Clune, J., & Ha, D. (2024). The AI Scientist: Towards fully automated open-ended scientific discovery. arXiv.

## 6. 代码改造建议

可在现有 `ashare-invest-agent` 基础上新增模块：

```text
backend/
  scientist/
    literature.py        # 文献事实抽取
    hypothesis.py        # 候选假设生成
    reviewer.py          # 反方审稿
    experiment_plan.py   # 实验计划生成
    factor_panel.py      # 因子面板与可观测时点对齐
    validation.py        # IC、回归、组合检验
```

前端新增 `ScientistTab.jsx`：

- 左侧：研究方向、样本池、样本期、数据源选择；
- 中间：多智能体过程日志；
- 右侧：假设卡片、审稿意见、实验结果、导出报告。

## 7. 作品亮点

1. **科学价值**：从“生成投研观点”升级到“生成可证伪科研假设”。
2. **技术深度**：多智能体 + 文献证据链 + 因子回测 + 统计检验。
3. **金融工程专业性**：严格处理未来函数、交易成本、样本偏差和稳健性。
4. **可落地性**：可复用现有 A 股投研 Agent，扩展成本低。
5. **展示性**：前端可以展示“AI 提出假设 -> AI 自我质疑 -> 人类确认 -> 自动验证”的完整科研闭环。

## 8. 需要导师重点把关的问题

1. 金融科学问题是否足够新颖，是否容易被评委认为只是普通量化投研。
2. 文本情绪和收益预测的因果表述是否过强，是否应改为“预测关系/条件相关”。
3. 样本筛选、停牌、涨跌停、幸存者偏差和公告发布时间处理是否严谨。
4. 统计显著性与经济显著性是否都能成立。
5. 论文标题、摘要和研究计划是否符合金融学术规范。
