# -*- coding: utf-8 -*-
"""NLP风险信号识别引擎。

技术路线：
1. 领域风险词典（基于风险分类体系扩展）做规则信号抽取；
2. jieba分词 + TF-IDF + 互补朴素贝叶斯(ComplementNB)做文本分类，留一法交叉验证；
3. 词典规则得分与ML概率线性融合，输出风险维度判定与命中信号词。

输入语料为案例库中60条真实事件描述文本；演示环节对模拟监测文本
（新闻标题风格，标注为演示样例）进行在线识别。
"""
import json

import jieba
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import LeaveOneOut, cross_val_predict
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import make_pipeline

from common import DIM_NAMES, DIM_ORDER, FIG_DIR, OUTPUT_DIR, load_cases, setup_matplotlib

# 领域风险信号词典：在风险分类体系72个风险点关键词基础上人工扩展
RISK_LEXICON = {
    "ALG": ["算法", "自动驾驶", "无人车", "无人驾驶", "模型", "幻觉", "失控", "失效", "召回",
            "对抗", "攻击", "投毒", "越狱", "提示词", "宕机", "中断", "事故", "碾压", "撞", "致死",
            "聊天机器人", "输出", "误导", "技术路线", "迭代", "DDoS", "漏洞", "安全事故", "判例", "虚构"],
    "DATA": ["数据", "个人信息", "隐私", "泄露", "合规", "跨境", "出境", "GDPR", "网络安全审查",
             "数据安全法", "个人信息保护法", "撞库", "黑客", "勒索", "爬取", "人脸", "虹膜",
             "生物特征", "基因", "遗传资源", "收集", "授权", "机密", "下架"],
    "ETH": ["伦理", "歧视", "偏见", "公平", "换脸", "深度伪造", "深度合成", "诈骗", "杀熟",
            "基因编辑", "伦理审查", "未成年", "青少年", "自杀", "舆情", "就业", "替代", "抵制",
            "性别", "价格歧视", "社会"],
    "IP": ["专利", "侵权", "知识产权", "商业秘密", "窃密", "窃取", "版权", "著作权", "训练数据",
           "开源协议", "许可证", "337调查", "诉讼", "起诉", "索赔", "判赔", "禁售", "水印",
           "复现", "唱片", "署名"],
    "GEO": ["实体清单", "出口管制", "断供", "制裁", "禁令", "芯片", "光刻机", "EUV", "GPU",
            "地缘", "国家安全", "CFIUS", "审查", "剥离", "退市", "黑名单", "拒绝令", "许可",
            "供应链", "代工", "封锁", "法案"],
    "FIN": ["融资", "估值", "破产", "清算", "重整", "资金链", "烧钱", "现金流", "IPO", "上市",
            "造假", "欺诈", "做空", "虚增", "夸大", "泡沫", "违约", "债务", "欠薪", "停产",
            "解散", "裁员", "倒闭", "挤兑", "商业化", "亏损"],
}


def make_tokenizer():
    for words in RISK_LEXICON.values():
        for w in words:
            jieba.add_word(w)
    return lambda text: [t for t in jieba.lcut(text) if len(t.strip()) > 1]


def lexicon_scores(text: str) -> dict:
    """词典规则：按维度统计命中信号词，得分归一化。"""
    hits = {d: [w for w in ws if w in text] for d, ws in RISK_LEXICON.items()}
    raw = {d: len(set(h)) for d, h in hits.items()}
    total = sum(raw.values()) or 1
    return {d: raw[d] / total for d in DIM_ORDER}, hits


def main():
    cases = load_cases()
    df = pd.DataFrame(cases)
    texts = (df["name"] + "。" + df["summary"]).tolist()
    labels = df["dimension"].tolist()

    tokenizer = make_tokenizer()
    pipe = make_pipeline(
        TfidfVectorizer(tokenizer=tokenizer, token_pattern=None, sublinear_tf=True,
                        ngram_range=(1, 2), min_df=1),
        ComplementNB(alpha=0.3),
    )

    # ---- 留一法交叉验证（小样本无偏估计）----
    pred_ml = cross_val_predict(pipe, texts, labels, cv=LeaveOneOut(), n_jobs=-1)

    # ---- 词典 + ML 融合（留一预测概率与词典分数线性加权）----
    proba_ml = cross_val_predict(pipe, texts, labels, cv=LeaveOneOut(),
                                 method="predict_proba", n_jobs=-1)
    classes = sorted(set(labels))
    fused_pred = []
    for i, text in enumerate(texts):
        lex, _ = lexicon_scores(text)
        fused = {c: 0.6 * proba_ml[i][classes.index(c)] + 0.4 * lex[c] for c in classes}
        fused_pred.append(max(fused, key=fused.get))

    acc_ml = float(np.mean(np.array(pred_ml) == np.array(labels)))
    acc_fused = float(np.mean(np.array(fused_pred) == np.array(labels)))
    print(f"[NLP] 留一交叉验证：TF-IDF+ComplementNB 准确率 = {acc_ml:.3f}")
    print(f"[NLP] 留一交叉验证：词典规则融合后 准确率 = {acc_fused:.3f}")
    print("\n== 融合模型分类报告 ==")
    report = classification_report(labels, fused_pred, target_names=None, digits=3)
    print(report)

    # ---- 混淆矩阵图 ----
    plt = setup_matplotlib()
    cm = confusion_matrix(labels, fused_pred, labels=DIM_ORDER)
    fig, ax = plt.subplots(figsize=(6.4, 5.4))
    im = ax.imshow(cm, cmap="Blues")
    ticklabels = [DIM_NAMES[d] for d in DIM_ORDER]
    ax.set_xticks(range(6), ticklabels, rotation=30, ha="right", fontsize=9)
    ax.set_yticks(range(6), ticklabels, fontsize=9)
    for i in range(6):
        for j in range(6):
            ax.text(j, i, cm[i, j], ha="center", va="center",
                    color="white" if cm[i, j] > cm.max() / 2 else "#333", fontsize=10)
    ax.set_xlabel("预测维度")
    ax.set_ylabel("真实维度")
    ax.set_title(f"风险维度识别混淆矩阵（留一交叉验证，融合模型准确率 {acc_fused:.1%}）", fontsize=11)
    fig.colorbar(im, shrink=0.8)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "nlp_confusion_matrix.png")
    plt.close(fig)

    # ---- 全量训练后的在线识别演示（监测文本为演示样例，非真实新闻）----
    pipe.fit(texts, labels)
    demo_texts = [
        "某AI大模型初创公司被曝未经授权爬取新闻网站百万篇文章用于模型训练，遭出版集团联合起诉索赔",
        "监管部门约谈某自动驾驶企业：路测车辆一周内发生三起追尾事故，要求暂停升级灰度推送",
        "某芯片设计公司核心EDA工具license被海外供应商暂停续期，研发流片计划被迫推迟",
        "某AI医疗公司前算法负责人离职创业，被指带走核心模型权重与标注数据，公司已提起商业秘密诉讼",
        "某AI陪伴应用被家长投诉诱导未成年人长时间付费聊天，平台连夜上线青少年模式",
        "某机器人独角兽B轮融资交割失败，账面现金仅能支撑四个月，启动裁员并暂停新产线建设",
        "某出海电商SaaS企业因欧盟用户数据回传境内服务器被当地监管立案调查",
    ]
    demo_results = []
    for t in demo_texts:
        proba = pipe.predict_proba([t])[0]
        lex, hits = lexicon_scores(t)
        fused = {c: 0.6 * proba[classes.index(c)] + 0.4 * lex[c] for c in classes}
        top = sorted(fused.items(), key=lambda kv: -kv[1])[:2]
        demo_results.append({
            "text": t,
            "top1": {"dim": top[0][0], "name": DIM_NAMES[top[0][0]], "score": round(top[0][1], 3),
                      "signals": hits[top[0][0]]},
            "top2": {"dim": top[1][0], "name": DIM_NAMES[top[1][0]], "score": round(top[1][1], 3)},
        })
        print(f"\n[识别] {t[:38]}…")
        print(f"  → 主风险: {DIM_NAMES[top[0][0]]}({top[0][1]:.2f}) 信号词: {hits[top[0][0]]}"
              f" | 次风险: {DIM_NAMES[top[1][0]]}({top[1][1]:.2f})")

    out = {
        "loocv_accuracy_ml": acc_ml,
        "loocv_accuracy_fused": acc_fused,
        "classification_report": report,
        "demo_note": "演示监测文本为模拟样例（非真实新闻），用于展示在线识别能力",
        "demo_results": demo_results,
    }
    with open(OUTPUT_DIR / "nlp_results.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n[NLP] 结果已保存 {OUTPUT_DIR / 'nlp_results.json'}")


if __name__ == "__main__":
    main()
