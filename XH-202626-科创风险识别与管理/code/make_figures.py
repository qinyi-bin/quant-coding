# -*- coding: utf-8 -*-
"""生成研究报告所需统计图表（基于真实案例库）。"""
import numpy as np
import pandas as pd

from common import (DIM_COLORS, DIM_NAMES, DIM_ORDER, FIG_DIR, LIFECYCLE_ORDER,
                    load_cases, load_taxonomy, setup_matplotlib)

plt = setup_matplotlib()


def fig_dimension_distribution(df):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    counts = df["dimension"].value_counts().reindex(DIM_ORDER)
    names = [DIM_NAMES[d] for d in DIM_ORDER]
    colors = [DIM_COLORS[d] for d in DIM_ORDER]
    axes[0].bar(names, counts.values, color=colors)
    for i, v in enumerate(counts.values):
        axes[0].text(i, v + 0.15, str(v), ha="center", fontsize=10)
    axes[0].set_title("案例库一级风险维度分布（n=60）")
    axes[0].set_ylabel("案例数")
    axes[0].tick_params(axis="x", rotation=20, labelsize=8.5)

    loss_by_dim = df.groupby("dimension")["loss_level"].mean().reindex(DIM_ORDER)
    axes[1].bar(names, loss_by_dim.values, color=colors)
    for i, v in enumerate(loss_by_dim.values):
        axes[1].text(i, v + 0.04, f"{v:.2f}", ha="center", fontsize=10)
    axes[1].set_title("各维度平均损失等级（1-5级）")
    axes[1].set_ylabel("平均损失等级")
    axes[1].tick_params(axis="x", rotation=20, labelsize=8.5)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "dimension_distribution.png")
    plt.close(fig)


def fig_year_trend(df):
    fig, ax = plt.subplots(figsize=(9.2, 4.2))
    pivot = pd.crosstab(df["year"], df["dimension"]).reindex(columns=DIM_ORDER, fill_value=0)
    years = pivot.index.tolist()
    bottom = np.zeros(len(years))
    for d in DIM_ORDER:
        ax.bar(years, pivot[d].values, bottom=bottom, label=DIM_NAMES[d], color=DIM_COLORS[d])
        bottom += pivot[d].values
    ax.set_title("2016-2025年科创企业重大风险事件年度分布（案例库）")
    ax.set_xlabel("年份")
    ax.set_ylabel("案例数")
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "year_trend.png")
    plt.close(fig)


def fig_lifecycle_heatmap(df):
    tax = load_taxonomy()
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
    # 左：理论暴露矩阵（来自taxonomy专家定标）
    M = np.array([[dim["lifecycle_exposure"][st] for st in LIFECYCLE_ORDER]
                  for dim in tax["dimensions"]])
    im0 = axes[0].imshow(M, cmap="YlOrRd", vmin=0, vmax=1)
    axes[0].set_xticks(range(4), LIFECYCLE_ORDER, fontsize=9)
    axes[0].set_yticks(range(6), [DIM_NAMES[d] for d in DIM_ORDER], fontsize=9)
    for i in range(6):
        for j in range(4):
            axes[0].text(j, i, f"{M[i, j]:.1f}", ha="center", va="center",
                         color="white" if M[i, j] > 0.65 else "#333", fontsize=9)
    axes[0].set_title("风险暴露度理论矩阵（专家定标）")
    fig.colorbar(im0, ax=axes[0], shrink=0.85)

    # 右：案例实证 加权损失矩阵
    df2 = df.copy()
    emp = (df2.groupby(["dimension", "lifecycle"])["loss_level"].sum()
           .unstack(fill_value=0).reindex(index=DIM_ORDER, columns=LIFECYCLE_ORDER, fill_value=0))
    im1 = axes[1].imshow(emp.values, cmap="YlGnBu")
    axes[1].set_xticks(range(4), LIFECYCLE_ORDER, fontsize=9)
    axes[1].set_yticks(range(6), [DIM_NAMES[d] for d in DIM_ORDER], fontsize=9)
    for i in range(6):
        for j in range(4):
            v = emp.values[i, j]
            axes[1].text(j, i, int(v), ha="center", va="center",
                         color="white" if v > emp.values.max() * 0.6 else "#333", fontsize=9)
    axes[1].set_title("案例实证：维度×阶段累计损失等级")
    fig.colorbar(im1, ax=axes[1], shrink=0.85)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "lifecycle_heatmap.png")
    plt.close(fig)


def fig_loss_severity(df):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    loss_counts = df["loss_level"].value_counts().sort_index()
    labels = ["1级·轻微", "2级·中等", "3级·重大", "4级·严重", "5级·灾难"]
    colors5 = ["#27AE60", "#F1C40F", "#E67E22", "#C0392B", "#7B241C"]
    axes[0].pie(loss_counts.values, labels=labels, autopct="%1.0f%%",
                colors=colors5, textprops={"fontsize": 9}, startangle=90)
    axes[0].set_title("损失等级分布：近半数为4-5级重大损失")

    region = df["region"].apply(
        lambda r: "中国(含中美博弈)" if ("中" in r) else ("美国" if "美国" in r else "其他海外"))
    rc = region.value_counts()
    axes[1].pie(rc.values, labels=rc.index, autopct="%1.0f%%",
                colors=["#E64B35", "#3C5488", "#00A087"], textprops={"fontsize": 9}, startangle=90)
    axes[1].set_title("案例地域分布")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "loss_severity.png")
    plt.close(fig)


def fig_framework():
    """'识-评-控-转-治'五位一体管理框架示意图。"""
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.axis("off")
    stages = [
        ("识\n智能识别", "#E64B35", ["NLP风险信号引擎", "知识图谱关联挖掘", "全生命周期风险清单"]),
        ("评\n量化评估", "#F39B7F", ["AHP×熵权组合赋权", "STAR-Risk指数", "四级动态预警"]),
        ("控\n过程管控", "#4DBBD5", ["敏捷风控嵌入研发", "红队测试与评测", "合规即代码"]),
        ("转\n风险转移", "#3C5488", ["研发中断险/算法责任险", "数据安全险/IP侵权险", "蒙特卡洛精算定价"]),
        ("治\n生态治理", "#00A087", ["风险数据资产化", "保险+服务+科技生态", "伦理治理与人才培育"]),
    ]
    for i, (title, color, items) in enumerate(stages):
        x = 0.02 + i * 0.20
        ax.add_patch(plt.Rectangle((x, 0.42), 0.165, 0.42, facecolor=color, alpha=0.92,
                                   edgecolor="white", lw=2, transform=ax.transAxes))
        ax.text(x + 0.082, 0.74, title, transform=ax.transAxes, ha="center", va="center",
                fontsize=14, color="white", fontweight="bold")
        for j, it in enumerate(items):
            ax.text(x + 0.082, 0.30 - j * 0.085, it, transform=ax.transAxes,
                    ha="center", va="center", fontsize=8.6, color="#333")
        if i < 4:
            ax.annotate("", xy=(x + 0.20, 0.63), xytext=(x + 0.168, 0.63),
                        xycoords=ax.transAxes, textcoords=ax.transAxes,
                        arrowprops=dict(arrowstyle="-|>", color="#666", lw=2))
    ax.text(0.5, 0.97, "“识—评—控—转—转—治”五位一体科创企业特有风险管理框架".replace("转—转", "转"),
            transform=ax.transAxes, ha="center", fontsize=14, fontweight="bold")
    ax.annotate("", xy=(0.06, 0.40), xytext=(0.94, 0.40), xycoords=ax.transAxes,
                arrowprops=dict(arrowstyle="-", color="#bbb", lw=1.2, ls="--"))
    ax.text(0.5, 0.045, "数据闭环：风险事件数据 → 模型迭代 → 定价优化 → 风险数据资产化（飞轮效应）",
            transform=ax.transAxes, ha="center", fontsize=10, color="#666")
    ax.annotate("", xy=(0.10, 0.10), xytext=(0.90, 0.10), xycoords=ax.transAxes,
                arrowprops=dict(arrowstyle="<|-", color="#999", lw=1.6,
                                connectionstyle="arc3,rad=0.0"))
    fig.savefig(FIG_DIR / "framework.png", bbox_inches="tight")
    plt.close(fig)


def main():
    df = pd.DataFrame(load_cases())
    fig_dimension_distribution(df)
    fig_year_trend(df)
    fig_lifecycle_heatmap(df)
    fig_loss_severity(df)
    fig_framework()
    print(f"[figures] 统计图表已输出至 {FIG_DIR}")
    for p in sorted(FIG_DIR.glob("*.png")):
        print("  -", p.name)


if __name__ == "__main__":
    main()
