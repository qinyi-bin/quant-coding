# XH-202626 科创企业特有风险的识别与管理

2026年"挑战杯"揭榜挂帅擂台赛参赛作品（发榜单位：中国青少年发展基金会，联合发榜：中国平安）。

**作品定位**：以"真实案例驱动 + AI技术赋能"构建科创企业特有风险的全生命周期智能风控体系，交付"数据底座 → AI识别引擎 → 量化评估 → 管理与金融方案"的完整闭环，全部代码可一键复现。

## 核心成果

| 成果 | 位置 | 说明 |
|---|---|---|
| 研究报告（PDF，25页） | `output/reports/XH-202626-…-研究报告.pdf` | 含摘要/八章正文/参考/三个附录 |
| 汇报PPT（PDF，18页16:9） | `output/reports/XH-202626-…-汇报PPT.pdf` | 比赛要求PPT以PDF提交 |
| 风险分类体系 | `data/risk_taxonomy.json` | 6维度·24子类·72风险点+生命周期暴露系数 |
| 真实案例库（60例） | `data/risk_cases.json` / `.csv` | 2016-2025公开案例，逐条标注信息来源 |
| NLP风险识别引擎 | `code/nlp_risk_identifier.py` | 词典×ML融合，留一交叉验证准确率93.3% |
| 风险知识图谱 | `code/knowledge_graph.py` | 152节点204边；GraphML+交互HTML+静态图 |
| STAR-Risk评分模型 | `code/risk_scoring.py` | AHP(CR=0.0052)×熵权组合赋权+四级预警+蒙特卡洛定价 |
| 可视化驾驶舱 | `output/risk_dashboard.html` | 玫瑰图/趋势/热力/桑基/词云/仪表盘六视图 |

## 快速复现

```bash
pip install -r requirements.txt      # Python 3.10+
python code/run_all.py               # 数据→NLP→图谱→评分→图表→驾驶舱
python code/generate_report.py       # 研究报告PDF（需系统含中文字体，如文泉驿微米黑）
python code/generate_ppt.py          # 汇报PPT PDF
```

全部输出落盘于 `output/`：图表（`figures/*.png`）、交互HTML、结构化结果JSON、PDF（`reports/`）。

## 数据真实性与置信度声明

- **已验证（真实数据）**：60条案例全部来自监管公告/法院文书/权威媒体，来源写入每条记录的 `source` 字段；滴滴80.26亿元罚款、Cruise牌照吊销时间线等关键事实已与监管机关原始公告逐字核对。报告中全部模型指标（NLP准确率、AHP一致性比率、蒙特卡洛分位数等）均为代码实际运行输出。
- **模拟演示（已显式标注）**：8家企业风险画像评分（`risk_scoring.py` 中 `DEMO_FIRMS`）与保险定价的频率/强度参数为方法论演示数据，落地需以真实尽调与承保数据替换。
- **待团队补充**：报告封面与PPT中的团队信息占位符；比赛另要求的团队介绍视频、合照与证件照需线下完成。

## 目录结构

```
XH-202626-科创风险识别与管理/
├── code/            # 8个Python模块（含run_all.py一键流水线）
├── data/            # 风险分类体系 + 60案例库
├── docs/            # 报告/PPT正文HTML源
├── output/
│   ├── figures/     # 11张统计与模型图表
│   ├── reports/     # 研究报告PDF + 汇报PPT PDF
│   ├── risk_dashboard.html        # 风险监测驾驶舱（交互）
│   ├── risk_knowledge_graph.html  # 知识图谱（交互）
│   └── *.json       # 各模块结构化运行结果
└── requirements.txt
```

## 作品提交清单（对照比赛方案第五条）

- [x] 研究报告（PDF）
- [x] 汇报PPT（PDF，名称与选题一致）
- [x] 附件：代码、数据集、可视化系统（真实可验证，一键复现）
- [ ] 团队视频介绍（mp4，≥90秒，≤1G，建议16:9）——需团队线下拍摄
- [ ] 团队合照与成员证件照（JPG）——需团队线下准备
- [ ] 盖章参赛报名表（系统审核通过版）——按方案第八条办理

提交方式：2026年9月5日前打包发送至 lizhijihua2026@qq.com，压缩包命名"选题名称－提报单位－团队名称－作品名称"。
