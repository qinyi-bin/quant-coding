# -*- coding: utf-8 -*-
"""科创企业风险知识图谱构建与分析。

实体类型：风险维度 / 风险子类 / 案例事件 / 企业 / 生命周期阶段
关系类型：属于(子类→维度)、归类(案例→子类)、涉及(案例→企业)、发生于(案例→阶段)

输出：
- GraphML 文件（可导入 Gephi / Neo4j 进一步分析）
- pyecharts 交互式图谱 HTML
- matplotlib 静态图谱（用于报告）
- 中心度分析结果 JSON
"""
import json

import networkx as nx
import pandas as pd

from common import (DIM_COLORS, DIM_NAMES, FIG_DIR, OUTPUT_DIR,
                    load_cases, load_taxonomy, setup_matplotlib)


def build_graph():
    tax = load_taxonomy()
    cases = load_cases()
    G = nx.Graph()

    for dim in tax["dimensions"]:
        G.add_node(f"DIM:{dim['code']}", label=DIM_NAMES[dim["code"]], ntype="维度",
                   color=DIM_COLORS[dim["code"]])
        for sub in dim["subcategories"]:
            G.add_node(f"SUB:{sub['code']}", label=sub["name"], ntype="子类",
                       color=DIM_COLORS[dim["code"]])
            G.add_edge(f"SUB:{sub['code']}", f"DIM:{dim['code']}", rel="属于")

    for st in ["初创期", "成长期", "成熟期", "出海拓展期"]:
        G.add_node(f"LC:{st}", label=st, ntype="生命周期", color="#999999")

    for c in cases:
        cid = f"CASE:{c['case_id']}"
        G.add_node(cid, label=c["name"], ntype="案例",
                   color=DIM_COLORS[c["dimension"]], loss=c["loss_level"], year=c["year"])
        G.add_edge(cid, f"SUB:{c['subcategory']}", rel="归类")
        G.add_edge(cid, f"LC:{c['lifecycle']}", rel="发生于")
        comp = c["company"].split("/")[0].split("(")[0]
        compid = f"COMP:{comp}"
        if compid not in G:
            G.add_node(compid, label=comp, ntype="企业", color="#D4A017")
        G.add_edge(cid, compid, rel="涉及")
    return G


def analyze(G):
    deg = nx.degree_centrality(G)
    btw = nx.betweenness_centrality(G)
    sub_nodes = [n for n, d in G.nodes(data=True) if d["ntype"] == "子类"]
    top_sub = sorted(sub_nodes, key=lambda n: deg[n], reverse=True)[:8]
    result = {
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "top_risk_subcategories_by_degree": [
            {"node": n, "label": G.nodes[n]["label"], "degree_centrality": round(deg[n], 4),
             "betweenness": round(btw[n], 4), "connected_cases": int(
                 sum(1 for nb in G.neighbors(n) if G.nodes[nb]["ntype"] == "案例"))}
            for n in top_sub
        ],
    }
    print(f"[KG] 节点数 {result['nodes']}，边数 {result['edges']}")
    print("[KG] 度中心性最高的风险子类（案例聚集热点）：")
    for r in result["top_risk_subcategories_by_degree"]:
        print(f"   {r['label']}: 关联案例 {r['connected_cases']} 个, 度中心性 {r['degree_centrality']}")
    with open(OUTPUT_DIR / "kg_analysis.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def export_graphml(G):
    H = nx.Graph()
    for n, d in G.nodes(data=True):
        H.add_node(n, **{k: str(v) for k, v in d.items()})
    for u, v, d in G.edges(data=True):
        H.add_edge(u, v, **{k: str(v_) for k, v_ in d.items()})
    nx.write_graphml(H, OUTPUT_DIR / "risk_knowledge_graph.graphml")
    print(f"[KG] GraphML 已导出 {OUTPUT_DIR / 'risk_knowledge_graph.graphml'}")


def draw_static(G):
    plt = setup_matplotlib()
    pos = nx.spring_layout(G, k=0.32, seed=42, iterations=120)
    fig, ax = plt.subplots(figsize=(13, 10))
    sizes, colors = [], []
    for n, d in G.nodes(data=True):
        colors.append(d["color"])
        sizes.append({"维度": 1500, "子类": 520, "生命周期": 900,
                      "案例": 110, "企业": 60}[d["ntype"]])
    nx.draw_networkx_edges(G, pos, alpha=0.25, width=0.7, ax=ax)
    nx.draw_networkx_nodes(G, pos, node_size=sizes, node_color=colors,
                           alpha=0.88, linewidths=0.4, edgecolors="white", ax=ax)
    big_labels = {n: d["label"] for n, d in G.nodes(data=True)
                  if d["ntype"] in ("维度", "生命周期")}
    sub_labels = {n: d["label"] for n, d in G.nodes(data=True) if d["ntype"] == "子类"}
    nx.draw_networkx_labels(G, pos, big_labels, font_size=10,
                            font_family="WenQuanYi Micro Hei", font_weight="bold", ax=ax)
    nx.draw_networkx_labels(G, pos, sub_labels, font_size=6.5,
                            font_family="WenQuanYi Micro Hei", ax=ax)
    ax.set_title("科创企业特有风险知识图谱（6维度-24子类-60案例-企业-生命周期）", fontsize=14)
    ax.axis("off")
    from matplotlib.lines import Line2D
    legend = [Line2D([0], [0], marker="o", color="w", markerfacecolor=c, markersize=10,
                     label=DIM_NAMES[d]) for d, c in DIM_COLORS.items()]
    legend.append(Line2D([0], [0], marker="o", color="w", markerfacecolor="#D4A017",
                         markersize=8, label="涉事企业"))
    legend.append(Line2D([0], [0], marker="o", color="w", markerfacecolor="#999999",
                         markersize=8, label="生命周期阶段"))
    ax.legend(handles=legend, loc="lower left", fontsize=9, framealpha=0.85)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "knowledge_graph.png")
    plt.close(fig)
    print(f"[KG] 静态图谱已输出 {FIG_DIR / 'knowledge_graph.png'}")


def draw_interactive(G):
    from pyecharts import options as opts
    from pyecharts.charts import Graph as EGraph

    cat_names = ["维度", "子类", "案例", "企业", "生命周期"]
    nodes, links = [], []
    for n, d in G.nodes(data=True):
        size = {"维度": 46, "子类": 22, "生命周期": 34, "案例": 12, "企业": 7}[d["ntype"]]
        nodes.append(opts.GraphNode(
            name=d["label"] if d["ntype"] != "企业" else f"{d['label']}",
            symbol_size=size, category=cat_names.index(d["ntype"]),
            itemstyle_opts=opts.ItemStyleOpts(color=d["color"]),
            label_opts=opts.LabelOpts(is_show=d["ntype"] in ("维度", "子类", "生命周期"),
                                      font_size=9)))
    name_of = {n: d["label"] for n, d in G.nodes(data=True)}
    seen = set()
    for u, v, d in G.edges(data=True):
        key = (name_of[u], name_of[v])
        if key in seen:
            continue
        seen.add(key)
        links.append(opts.GraphLink(source=name_of[u], target=name_of[v], value=d["rel"]))

    chart = (
        EGraph(init_opts=opts.InitOpts(width="1400px", height="860px",
                                       page_title="科创企业风险知识图谱"))
        .add("", nodes, links, categories=[opts.GraphCategory(name=c) for c in cat_names],
             repulsion=320, layout="force", is_roam=True, is_draggable=True,
             linestyle_opts=opts.LineStyleOpts(curve=0.15, opacity=0.4),
             label_opts=opts.LabelOpts(position="right"))
        .set_global_opts(
            title_opts=opts.TitleOpts(title="科创企业特有风险知识图谱",
                                      subtitle="6维度·24子类·60真实公开案例 | 可拖拽缩放交互"),
            legend_opts=opts.LegendOpts(orient="vertical", pos_left="2%", pos_top="20%"))
    )
    out = OUTPUT_DIR / "risk_knowledge_graph.html"
    chart.render(str(out))
    print(f"[KG] 交互式图谱已输出 {out}")


def main():
    G = build_graph()
    analyze(G)
    export_graphml(G)
    draw_static(G)
    draw_interactive(G)


if __name__ == "__main__":
    main()
