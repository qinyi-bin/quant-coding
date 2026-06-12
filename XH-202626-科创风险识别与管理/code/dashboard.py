# -*- coding: utf-8 -*-
"""科创企业风险监测可视化驾驶舱（单页交互式HTML，pyecharts实现）。

包含：风险维度玫瑰图、年度趋势堆叠柱、维度×阶段热力图、
维度→阶段→损失等级桑基图、风险信号词云、模拟企业评分仪表盘。
"""
import json

import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Bar, Gauge, HeatMap, Page, Pie, Sankey, WordCloud

from common import (DIM_COLORS, DIM_NAMES, DIM_ORDER, LIFECYCLE_ORDER,
                    OUTPUT_DIR, load_cases)
from nlp_risk_identifier import RISK_LEXICON

W = "1180px"


def chart_rose(df):
    counts = df["dimension"].value_counts().reindex(DIM_ORDER)
    data = [(DIM_NAMES[d], int(counts[d])) for d in DIM_ORDER]
    pie = (
        Pie(init_opts=opts.InitOpts(width=W, height="420px"))
        .add("案例数", data, radius=["18%", "62%"], rosetype="area",
             label_opts=opts.LabelOpts(formatter="{b}: {c}个 ({d}%)", font_size=11))
        .set_colors([DIM_COLORS[d] for d in DIM_ORDER])
        .set_global_opts(
            title_opts=opts.TitleOpts(title="一级风险维度案例分布",
                                      subtitle="基于60个真实公开案例(2016-2025)"),
            legend_opts=opts.LegendOpts(pos_top="6%", pos_left="60%", orient="vertical"))
    )
    return pie


def chart_trend(df):
    pivot = pd.crosstab(df["year"], df["dimension"]).reindex(columns=DIM_ORDER, fill_value=0)
    bar = Bar(init_opts=opts.InitOpts(width=W, height="420px"))
    bar.add_xaxis([str(y) for y in pivot.index])
    for d in DIM_ORDER:
        bar.add_yaxis(DIM_NAMES[d], pivot[d].tolist(), stack="total",
                      color=DIM_COLORS[d], label_opts=opts.LabelOpts(is_show=False))
    bar.set_global_opts(
        title_opts=opts.TitleOpts(title="风险事件年度演化趋势",
                                  subtitle="地缘与数据合规风险2019年后显著抬升"),
        tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        legend_opts=opts.LegendOpts(pos_top="8%"),
        datazoom_opts=[opts.DataZoomOpts(type_="inside")])
    return bar


def chart_heatmap(df):
    emp = (df.groupby(["dimension", "lifecycle"])["loss_level"].sum()
           .unstack(fill_value=0).reindex(index=DIM_ORDER, columns=LIFECYCLE_ORDER, fill_value=0))
    data = [[j, i, int(emp.values[i, j])] for i in range(6) for j in range(4)]
    hm = (
        HeatMap(init_opts=opts.InitOpts(width=W, height="420px"))
        .add_xaxis(LIFECYCLE_ORDER)
        .add_yaxis("累计损失等级", [DIM_NAMES[d] for d in DIM_ORDER],
                   [[d[0], d[1], d[2]] for d in
                    [[j, i, int(emp.values[i, j])] for i in range(6) for j in range(4)]],
                   label_opts=opts.LabelOpts(is_show=True, position="inside"))
        .set_global_opts(
            title_opts=opts.TitleOpts(title="风险热力图：维度 × 生命周期阶段",
                                      subtitle="数值为案例累计损失等级，颜色越深风险敞口越大"),
            visualmap_opts=opts.VisualMapOpts(min_=0, max_=int(emp.values.max()),
                                              orient="horizontal", pos_left="center"))
    )
    return hm


def chart_sankey(df):
    nodes, links = [], []
    dim_nodes = [DIM_NAMES[d] for d in DIM_ORDER]
    loss_nodes = [f"{i}级损失" for i in range(1, 6)]
    for n in dim_nodes + LIFECYCLE_ORDER + loss_nodes:
        nodes.append({"name": n})
    g1 = df.groupby(["dimension", "lifecycle"]).size()
    for (d, lc), v in g1.items():
        links.append({"source": DIM_NAMES[d], "target": lc, "value": int(v)})
    g2 = df.groupby(["lifecycle", "loss_level"]).size()
    for (lc, ll), v in g2.items():
        links.append({"source": lc, "target": f"{ll}级损失", "value": int(v)})
    sk = (
        Sankey(init_opts=opts.InitOpts(width=W, height="520px"))
        .add("案例流向", nodes, links,
             linestyle_opt=opts.LineStyleOpts(opacity=0.3, curve=0.5, color="source"),
             label_opts=opts.LabelOpts(position="right", font_size=11),
             node_gap=6)
        .set_global_opts(title_opts=opts.TitleOpts(
            title="风险传导桑基图：风险维度 → 生命周期阶段 → 损失等级"))
    )
    return sk


def chart_wordcloud(df):
    import jieba
    from collections import Counter
    text = "。".join(df["summary"])
    for ws in RISK_LEXICON.values():
        for w in ws:
            jieba.add_word(w)
    words = [w for w in jieba.lcut(text) if len(w) >= 2]
    stop = {"公司", "企业", "美国", "中国", "2023", "2024", "服务", "相关", "进行", "用户",
            "万元", "亿元", "美元", "欧元", "业务", "全球", "引发", "导致", "成为", "要求"}
    freq = Counter(w for w in words if w not in stop).most_common(120)
    wc = (
        WordCloud(init_opts=opts.InitOpts(width=W, height="460px"))
        .add("", freq, word_size_range=[14, 70], shape="circle")
        .set_global_opts(title_opts=opts.TitleOpts(
            title="风险信号词云", subtitle="基于案例库文本jieba分词统计"))
    )
    return wc


def chart_gauges():
    with open(OUTPUT_DIR / "scoring_results.json", encoding="utf-8") as f:
        scoring = json.load(f)
    top = scoring["firm_scores"][0]
    g = (
        Gauge(init_opts=opts.InitOpts(width=W, height="420px"))
        .add("STAR-Risk", [(top["name"], top["star_risk_index"])],
             min_=0, max_=100,
             axisline_opts=opts.AxisLineOpts(linestyle_opts=opts.LineStyleOpts(
                 color=[(0.4, "#27AE60"), (0.55, "#F1C40F"), (0.7, "#E67E22"), (1, "#C0392B")],
                 width=24)),
             detail_label_opts=opts.GaugeDetailOpts(formatter="{value}", font_size=28))
        .set_global_opts(title_opts=opts.TitleOpts(
            title="STAR-Risk 指数仪表盘（最高风险模拟企业）",
            subtitle=f"{top['name']} | {top['grade']} | 数据为模拟演示"))
    )
    return g


def main():
    df = pd.DataFrame(load_cases())
    page = Page(layout=Page.SimplePageLayout, page_title="科创企业特有风险监测驾驶舱")
    page.add(chart_rose(df), chart_trend(df), chart_heatmap(df),
             chart_sankey(df), chart_wordcloud(df), chart_gauges())
    out = OUTPUT_DIR / "risk_dashboard.html"
    page.render(str(out))
    print(f"[dashboard] 风险监测驾驶舱已输出 {out}")


if __name__ == "__main__":
    main()
