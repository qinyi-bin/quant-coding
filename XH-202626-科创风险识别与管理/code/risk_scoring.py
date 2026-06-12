# -*- coding: utf-8 -*-
"""科创企业特有风险量化评分模型（STAR-Risk Index）。

方法论：
1. AHP层次分析法：基于专家判断矩阵计算6个风险维度的主观权重，并做一致性检验(CR<0.1)；
2. 熵权法：基于60个真实案例构建的"维度×损失等级"频次矩阵计算客观权重；
3. 组合权重：主客观权重几何平均后归一化；
4. 企业风险画像评分：对企业在6个维度的暴露度(0-100)加权得到STAR-Risk指数，
   按生命周期阶段暴露系数修正，输出四级预警(红/橙/黄/绿)；
5. 蒙特卡洛模拟：以"研发中断险"为例演示风险定价——频率(泊松)×强度(对数正态)
   模拟年化损失分布，计算纯保费与99%VaR资本占用。

注：第4步企业画像为模拟演示数据（已显式标注），其余计算均基于真实案例库。
"""
import json

import numpy as np
import pandas as pd

from common import (DIM_NAMES, DIM_ORDER, FIG_DIR, OUTPUT_DIR,
                    load_cases, load_taxonomy, setup_matplotlib)

RI_TABLE = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32}


def ahp_weights():
    """专家判断矩阵（1-9标度），顺序: ALG, DATA, ETH, IP, GEO, FIN。

    判断依据：课题组结合案例库高损失占比与监管处罚力度讨论确定，
    数据合规(滴滴80.26亿罚款级)与算法安全(吊销牌照级)赋予较高重要性。
    """
    A = np.array([
        #ALG  DATA  ETH   IP   GEO  FIN
        [1,   1/2,  3,    2,   1,   1],    # ALG
        [2,   1,    4,    3,   2,   2],    # DATA
        [1/3, 1/4,  1,    1/2, 1/3, 1/3],  # ETH
        [1/2, 1/3,  2,    1,   1/2, 1/2],  # IP
        [1,   1/2,  3,    2,   1,   1],    # GEO
        [1,   1/2,  3,    2,   1,   1],    # FIN
    ])
    eigvals, eigvecs = np.linalg.eig(A)
    idx = np.argmax(eigvals.real)
    w = np.abs(eigvecs[:, idx].real)
    w = w / w.sum()
    lam = eigvals[idx].real
    n = A.shape[0]
    CI = (lam - n) / (n - 1)
    CR = CI / RI_TABLE[n]
    return dict(zip(DIM_ORDER, w)), lam, CI, CR


def entropy_weights():
    """熵权法：用案例库的 维度×损失等级 加权频次矩阵作为评价矩阵。"""
    df = pd.DataFrame(load_cases())
    mat = pd.crosstab(df["loss_level"], df["dimension"]).reindex(columns=DIM_ORDER, fill_value=0)
    # 按损失等级加权（等级越高权重越大），得到各维度在不同损失档位的暴露强度
    X = mat.values.astype(float) * np.array([[1], [2], [3], [4], [5]])[: len(mat)]
    P = X / X.sum(axis=0, keepdims=True)
    P = np.where(P == 0, 1e-12, P)
    k = 1.0 / np.log(P.shape[0])
    e = -k * (P * np.log(P)).sum(axis=0)
    d = 1 - e
    w = d / d.sum()
    return dict(zip(DIM_ORDER, w))


def combine(w1, w2):
    raw = {d: np.sqrt(w1[d] * w2[d]) for d in DIM_ORDER}
    s = sum(raw.values())
    return {d: raw[d] / s for d in DIM_ORDER}


# ---- 模拟企业画像（演示数据，非真实企业评分）----
DEMO_FIRMS = [
    {"name": "企业A·大模型独角兽", "stage": "成长期",
     "exposure": {"ALG": 78, "DATA": 82, "ETH": 60, "IP": 75, "GEO": 70, "FIN": 65}},
    {"name": "企业B·自动驾驶方案商", "stage": "成长期",
     "exposure": {"ALG": 90, "DATA": 55, "ETH": 50, "IP": 45, "GEO": 40, "FIN": 70}},
    {"name": "企业C·AI医疗影像", "stage": "初创期",
     "exposure": {"ALG": 60, "DATA": 75, "ETH": 70, "IP": 40, "GEO": 25, "FIN": 80}},
    {"name": "企业D·AI芯片设计", "stage": "成长期",
     "exposure": {"ALG": 45, "DATA": 30, "ETH": 20, "IP": 60, "GEO": 92, "FIN": 72}},
    {"name": "企业E·跨境电商SaaS", "stage": "出海拓展期",
     "exposure": {"ALG": 35, "DATA": 85, "ETH": 30, "IP": 50, "GEO": 65, "FIN": 45}},
    {"name": "企业F·成熟平台企业", "stage": "成熟期",
     "exposure": {"ALG": 50, "DATA": 60, "ETH": 55, "IP": 40, "GEO": 45, "FIN": 25}},
    {"name": "企业G·AIGC内容平台", "stage": "初创期",
     "exposure": {"ALG": 65, "DATA": 58, "ETH": 80, "IP": 85, "GEO": 30, "FIN": 75}},
    {"name": "企业H·机器人集成商", "stage": "成熟期",
     "exposure": {"ALG": 55, "DATA": 35, "ETH": 35, "IP": 45, "GEO": 50, "FIN": 40}},
]


def grade(score):
    if score >= 70:
        return "红色预警"
    if score >= 55:
        return "橙色关注"
    if score >= 40:
        return "黄色提示"
    return "绿色正常"


def score_firms(weights):
    tax = load_taxonomy()
    stage_coef = {}
    for dim in tax["dimensions"]:
        for st, v in dim["lifecycle_exposure"].items():
            stage_coef.setdefault(st, {})[dim["code"]] = v
    results = []
    for firm in DEMO_FIRMS:
        coef = stage_coef[firm["stage"]]
        adj = {d: firm["exposure"][d] * (0.6 + 0.4 * coef[d]) for d in DIM_ORDER}
        idx = sum(weights[d] * adj[d] for d in DIM_ORDER)
        results.append({
            "name": firm["name"], "stage": firm["stage"],
            "raw_exposure": firm["exposure"],
            "adjusted": {d: round(adj[d], 1) for d in DIM_ORDER},
            "star_risk_index": round(idx, 1), "grade": grade(idx),
            "top_dims": sorted(DIM_ORDER, key=lambda d: -weights[d] * adj[d])[:2],
        })
    return sorted(results, key=lambda r: -r["star_risk_index"])


def monte_carlo_pricing(seed=2026, n=100_000):
    """研发中断险定价演示：年事故频率泊松(λ=0.35)，单次损失对数正态。

    参数依据：案例库中成长期企业重大风险事件频率与损失量级的保守估计
    （定性校准，演示方法论；实际定价需以承保数据为准）。
    """
    rng = np.random.default_rng(seed)
    lam = 0.35
    mu, sigma = np.log(800), 1.0   # 单次损失中位数约800万元
    counts = rng.poisson(lam, n)
    losses = np.zeros(n)
    for k in range(1, counts.max() + 1):
        mask = counts >= k
        losses[mask] += rng.lognormal(mu, sigma, mask.sum())
    pure_premium = losses.mean()
    var99 = np.quantile(losses, 0.99)
    tvar99 = losses[losses >= var99].mean()
    return {
        "simulations": n, "annual_freq_lambda": lam,
        "severity_median_wan": 800.0,
        "pure_premium_wan": round(float(pure_premium), 1),
        "VaR99_wan": round(float(var99), 1),
        "TVaR99_wan": round(float(tvar99), 1),
        "prob_no_loss": round(float((losses == 0).mean()), 3),
    }, losses


def plots(w_ahp, w_ent, w_comb, firms, losses):
    plt = setup_matplotlib()
    # 权重对比图
    fig, ax = plt.subplots(figsize=(8.4, 4.6))
    x = np.arange(6)
    names = [DIM_NAMES[d] for d in DIM_ORDER]
    ax.bar(x - 0.25, [w_ahp[d] for d in DIM_ORDER], 0.25, label="AHP主观权重", color="#3C5488")
    ax.bar(x, [w_ent[d] for d in DIM_ORDER], 0.25, label="熵权法客观权重", color="#4DBBD5")
    ax.bar(x + 0.25, [w_comb[d] for d in DIM_ORDER], 0.25, label="组合权重", color="#E64B35")
    ax.set_xticks(x, names, fontsize=9, rotation=15)
    ax.set_ylabel("权重")
    ax.set_title("风险维度权重：AHP × 熵权法组合赋权")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "weights_comparison.png")
    plt.close(fig)

    # 企业评分横向条形图
    fig, ax = plt.subplots(figsize=(8.4, 4.8))
    cmap = {"红色预警": "#C0392B", "橙色关注": "#E67E22", "黄色提示": "#F1C40F", "绿色正常": "#27AE60"}
    names_f = [f["name"] for f in firms][::-1]
    vals = [f["star_risk_index"] for f in firms][::-1]
    cols = [cmap[f["grade"]] for f in firms][::-1]
    ax.barh(names_f, vals, color=cols)
    for i, v in enumerate(vals):
        ax.text(v + 0.6, i, f"{v:.1f}", va="center", fontsize=9)
    ax.axvline(70, ls="--", c="#C0392B", lw=1)
    ax.axvline(55, ls="--", c="#E67E22", lw=1)
    ax.axvline(40, ls="--", c="#F1C40F", lw=1)
    ax.set_xlabel("STAR-Risk 指数（模拟企业画像演示）")
    ax.set_title("八家模拟科创企业风险指数与四级预警")
    ax.set_xlim(0, max(vals) + 10)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "firm_scores.png")
    plt.close(fig)

    # 蒙特卡洛损失分布
    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    pos = losses[losses > 0]
    ax.hist(pos, bins=120, range=(0, np.quantile(pos, 0.99)), color="#4DBBD5", alpha=0.85)
    ax.axvline(losses.mean(), color="#E64B35", ls="-", lw=1.6,
               label=f"纯保费(期望损失) {losses.mean():.0f}万元")
    ax.axvline(np.quantile(losses, 0.99), color="#3C5488", ls="--", lw=1.6,
               label=f"99% VaR {np.quantile(losses, 0.99):.0f}万元")
    ax.set_xlabel("年化损失（万元）")
    ax.set_ylabel("模拟频数")
    ax.set_title("研发中断险年化损失蒙特卡洛模拟（10万次，参数为保守演示校准）")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "monte_carlo_loss.png")
    plt.close(fig)

    # 模拟企业雷达图（取前4家）
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.6), subplot_kw={"projection": "polar"})
    angles = np.linspace(0, 2 * np.pi, 7)
    for ax_, f in zip(axes, firms[:4]):
        vals_r = [f["adjusted"][d] for d in DIM_ORDER] + [f["adjusted"][DIM_ORDER[0]]]
        ax_.plot(angles, vals_r, color="#E64B35", lw=1.5)
        ax_.fill(angles, vals_r, color="#E64B35", alpha=0.25)
        ax_.set_xticks(angles[:-1])
        ax_.set_xticklabels([DIM_NAMES[d][:4] for d in DIM_ORDER], fontsize=7)
        ax_.set_ylim(0, 100)
        ax_.set_yticklabels([])
        ax_.set_title(f"{f['name']}\n指数{f['star_risk_index']} {f['grade']}", fontsize=8.5)
    fig.suptitle("高风险企业六维画像雷达图（模拟演示）", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "firm_radar.png")
    plt.close(fig)


def main():
    w_ahp, lam, CI, CR = ahp_weights()
    print(f"[AHP] 最大特征值 λmax={lam:.4f}, CI={CI:.4f}, CR={CR:.4f} "
          f"({'通过' if CR < 0.1 else '未通过'}一致性检验)")
    for d in DIM_ORDER:
        print(f"   {DIM_NAMES[d]}: {w_ahp[d]:.4f}")

    w_ent = entropy_weights()
    print("[熵权] 客观权重:", {DIM_NAMES[d]: round(w_ent[d], 4) for d in DIM_ORDER})

    w_comb = combine(w_ahp, w_ent)
    print("[组合] 最终权重:", {DIM_NAMES[d]: round(w_comb[d], 4) for d in DIM_ORDER})

    firms = score_firms(w_comb)
    print("\n== 模拟企业 STAR-Risk 指数（演示数据）==")
    for f in firms:
        print(f"   {f['name']}({f['stage']}): {f['star_risk_index']}  {f['grade']}  "
              f"主要风险源: {', '.join(DIM_NAMES[d] for d in f['top_dims'])}")

    pricing, losses = monte_carlo_pricing()
    print("\n== 研发中断险蒙特卡洛定价演示 ==")
    print(f"   纯保费(期望损失): {pricing['pure_premium_wan']}万元/年")
    print(f"   99%VaR: {pricing['VaR99_wan']}万元, TVaR99: {pricing['TVaR99_wan']}万元")
    print(f"   全年无事故概率: {pricing['prob_no_loss']:.1%}")

    plots(w_ahp, w_ent, w_comb, firms, losses)
    out = {
        "ahp": {"weights": {d: round(w_ahp[d], 4) for d in DIM_ORDER},
                 "lambda_max": round(lam, 4), "CI": round(CI, 4), "CR": round(CR, 4)},
        "entropy_weights": {d: round(w_ent[d], 4) for d in DIM_ORDER},
        "combined_weights": {d: round(w_comb[d], 4) for d in DIM_ORDER},
        "demo_note": "企业画像为模拟演示数据；权重计算基于真实案例库与专家判断矩阵",
        "firm_scores": firms,
        "insurance_pricing_demo": pricing,
    }
    with open(OUTPUT_DIR / "scoring_results.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n[评分] 结果与图表已输出至 output/")


if __name__ == "__main__":
    main()
