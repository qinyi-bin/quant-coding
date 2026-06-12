# -*- coding: utf-8 -*-
"""组装研究报告HTML并用WeasyPrint导出PDF（封面+目录+正文+动态附录）。"""
import json

from common import BASE_DIR, DIM_NAMES, FIG_DIR, REPORT_DIR, load_cases, load_taxonomy

DOCS = BASE_DIR / "docs"

CSS = """
@page {
  size: A4; margin: 2.2cm 2.0cm 2.4cm 2.0cm;
  @bottom-center { content: counter(page); font-size: 9pt; color: #888; }
}
@page cover { margin: 0; @bottom-center { content: none; } }
* { box-sizing: border-box; }
body { font-family: "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif;
       font-size: 10.5pt; line-height: 1.78; color: #222; }
.cover { page: cover; height: 297mm; width: 210mm;
  background: linear-gradient(160deg, #0f2350 0%, #1d4380 55%, #2a6bb5 100%);
  color: #fff; padding: 30mm 22mm; }
.cover .badge { font-size: 11pt; letter-spacing: 2px; border: 1px solid rgba(255,255,255,.55);
  display: inline-block; padding: 4px 14px; border-radius: 14px; }
.cover h1 { font-size: 27pt; margin: 36mm 0 6mm; line-height: 1.5; }
.cover h2 { font-size: 14pt; font-weight: normal; color: #cfe0f5; margin: 0 0 30mm; }
.cover .meta { font-size: 11pt; color: #d8e6f7; line-height: 2.3; margin-top: 24mm; }
.cover .line { width: 52mm; height: 3px; background: #6fb1ff; margin: 8mm 0; }
h1 { font-size: 16pt; color: #0f2350; border-left: 6px solid #2a6bb5;
     padding-left: 10px; margin: 26px 0 12px; page-break-after: avoid; }
h2 { font-size: 12.5pt; color: #1d4380; margin: 18px 0 8px; page-break-after: avoid; }
p { margin: 6px 0; text-align: justify; }
table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 9pt;
        page-break-inside: avoid; }
th { background: #1d4380; color: #fff; padding: 6px 7px; text-align: left; }
td { border: 1px solid #c9d6e8; padding: 5px 7px; vertical-align: top; }
tr:nth-child(even) td { background: #f3f7fc; }
.fig { text-align: center; margin: 14px 0; page-break-inside: avoid; }
.fig img { max-width: 100%; }
.cap { font-size: 9pt; color: #555; margin-top: 4px; }
.abstract-box { background: #f3f7fc; border: 1px solid #c9d6e8; border-radius: 6px;
  padding: 14px 18px; }
.keywords { margin-top: 10px; }
.toc { page-break-after: always; }
.toc h1 { border: none; text-align: center; }
.toc ul { list-style: none; padding-left: 6px; line-height: 2.2; }
.toc a { color: #1d4380; text-decoration: none; }
.refs p { font-size: 9.5pt; }
.note { background: #fff8e6; border-left: 4px solid #e6a817; padding: 8px 12px;
  font-size: 9.5pt; }
.appx td { font-size: 8.2pt; }
"""

COVER = """
<div class="cover">
  <div class="badge">2026年"挑战杯"揭榜挂帅擂台赛 · 题目编号 XH-202626</div>
  <h1>科创企业特有风险的识别与管理<br/>——AI驱动的全生命周期智能风控体系研究</h1>
  <div class="line"></div>
  <h2>基于60个真实公开案例的风险分类体系、NLP识别引擎、<br/>知识图谱与STAR-Risk量化评分模型</h2>
  <div class="meta">
    发榜单位：中国青少年发展基金会（联合发榜：中国平安）<br/>
    作品形式：研究报告 + 可运行原型系统 + 可视化驾驶舱<br/>
    参赛团队：________________（提交前填写）<br/>
    完成时间：2026年6月
  </div>
</div>
"""

TOC = """
<div class="toc">
<h1>目　录</h1>
<ul>
<li><a href="#abstract">摘要</a></li>
<li><a href="#ch1">一、研究背景与意义</a></li>
<li><a href="#ch2">二、政策环境与研究现状综述</a></li>
<li><a href="#ch3">三、基于真实案例的特有风险识别体系</a></li>
<li><a href="#ch4">四、AI驱动的风险智能识别技术方案</a></li>
<li><a href="#ch5">五、"识—评—控—转—治"五位一体风险管理方案</a></li>
<li><a href="#ch6">六、典型案例深度剖析</a></li>
<li><a href="#ch7">七、落地路径与可行性分析</a></li>
<li><a href="#ch8">八、结论与展望</a></li>
<li><a href="#refs">参考资料与数据来源说明</a></li>
<li><a href="#appA">附录A　风险分类体系全表（6维·24类·72点）</a></li>
<li><a href="#appB">附录B　公开案例库清单（60例）</a></li>
<li><a href="#appC">附录C　代码与可验证性说明</a></li>
</ul>
</div>
"""


def appendix_a():
    tax = load_taxonomy()
    rows = []
    for dim in tax["dimensions"]:
        for sub in dim["subcategories"]:
            pts = "；".join(sub["points"])
            rows.append(f"<tr><td>{DIM_NAMES[dim['code']]}（{dim['code']}）</td>"
                        f"<td>{sub['code']} {sub['name']}</td><td>{pts}</td></tr>")
    return ('<h1 id="appA">附录A　风险分类体系全表</h1>'
            '<table class="appx"><tr><th style="width:18%">一级维度</th>'
            '<th style="width:22%">二级风险类</th><th>三级风险点</th></tr>'
            + "".join(rows) + "</table>")


def appendix_b():
    cases = load_cases()
    rows = []
    for c in cases:
        rows.append(
            f"<tr><td>{c['case_id']}</td><td>{c['name']}</td><td>{c['year']}</td>"
            f"<td>{DIM_NAMES[c['dimension']]}</td><td>{c['lifecycle']}</td>"
            f"<td>{c['loss_level']}</td><td>{c['source']}</td></tr>")
    return ('<h1 id="appB">附录B　公开案例库清单（60例）</h1>'
            '<p class="note">完整字段（事件摘要、处置结果等）见随附数据文件 '
            'data/risk_cases.json / risk_cases.csv。</p>'
            '<table class="appx"><tr><th>编号</th><th>事件名称</th><th>年份</th>'
            '<th>风险维度</th><th>阶段</th><th>损失级</th><th>信息来源</th></tr>'
            + "".join(rows) + "</table>")


APPENDIX_C = """
<h1 id="appC">附录C　代码与可验证性说明</h1>
<p>随报告提交的原型系统目录结构如下，全部结果可一键复现：</p>
<table>
<tr><th>路径</th><th>说明</th></tr>
<tr><td>data/risk_taxonomy.json</td><td>风险分类体系（6维24类72点+生命周期暴露系数）</td></tr>
<tr><td>data/risk_cases.json / .csv</td><td>60个真实公开案例库（含逐条信息来源）</td></tr>
<tr><td>code/nlp_risk_identifier.py</td><td>NLP风险信号识别引擎（词典×ML融合，留一交叉验证）</td></tr>
<tr><td>code/knowledge_graph.py</td><td>风险知识图谱构建、中心度分析、GraphML导出与可视化</td></tr>
<tr><td>code/risk_scoring.py</td><td>STAR-Risk评分模型（AHP+熵权+蒙特卡洛定价演示）</td></tr>
<tr><td>code/dashboard.py</td><td>风险监测可视化驾驶舱（交互式HTML）</td></tr>
<tr><td>code/run_all.py</td><td>一键运行全流程</td></tr>
<tr><td>output/</td><td>全部运行产出：图表、交互图谱、驾驶舱、结构化结果JSON</td></tr>
</table>
<p>运行方式：<b>pip install -r requirements.txt && python code/run_all.py</b>（Python 3.10+，
依赖均为开源组件）。报告中全部模型指标（NLP准确率93.3%、AHP CR=0.0052、蒙特卡洛定价等）
均为上述代码实际运行输出。</p>
"""


def main():
    parts = []
    for name in ["report_part1.html", "report_part2.html", "report_part3.html"]:
        parts.append((DOCS / name).read_text(encoding="utf-8"))
    body = "".join(parts).replace("FIGDIR", FIG_DIR.as_uri())

    html = (f"<!DOCTYPE html><html lang='zh'><head><meta charset='utf-8'>"
            f"<title>XH-202626 研究报告</title></head><body>"
            f"{COVER}{TOC}{body}{appendix_a()}{appendix_b()}{APPENDIX_C}"
            f"</body></html>")

    html_path = REPORT_DIR / "研究报告.html"
    html_path.write_text(html, encoding="utf-8")

    from weasyprint import CSS as WCSS
    from weasyprint import HTML
    pdf_path = REPORT_DIR / "XH-202626-科创企业特有风险的识别与管理-研究报告.pdf"
    HTML(string=html, base_url=str(BASE_DIR)).write_pdf(
        str(pdf_path), stylesheets=[WCSS(string=CSS)])
    print(f"[report] 研究报告PDF已生成: {pdf_path}")
    print(f"[report] 大小: {pdf_path.stat().st_size / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
