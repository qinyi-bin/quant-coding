# -*- coding: utf-8 -*-
"""案例库JSON转CSV并输出基础统计概览。"""
import pandas as pd
from common import DATA_DIR, OUTPUT_DIR, DIM_NAMES, load_cases


def main():
    cases = load_cases()
    df = pd.DataFrame(cases)
    df["dimension_name"] = df["dimension"].map(DIM_NAMES)
    csv_path = DATA_DIR / "risk_cases.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    print(f"[build_dataset] 案例总数: {len(df)}，已导出 {csv_path}")

    print("\n== 一级风险维度分布 ==")
    print(df["dimension_name"].value_counts().to_string())
    print("\n== 生命周期阶段分布 ==")
    print(df["lifecycle"].value_counts().to_string())
    print("\n== 损失等级分布 ==")
    print(df["loss_level"].value_counts().sort_index().to_string())
    print("\n== 年份范围 ==")
    print(f"{df['year'].min()} - {df['year'].max()}")

    stats = {
        "total": int(len(df)),
        "by_dimension": df["dimension_name"].value_counts().to_dict(),
        "by_lifecycle": df["lifecycle"].value_counts().to_dict(),
        "by_loss": {int(k): int(v) for k, v in df["loss_level"].value_counts().items()},
        "high_loss_ratio": float((df["loss_level"] >= 4).mean()),
    }
    import json
    with open(OUTPUT_DIR / "dataset_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f"\n高损失(4-5级)案例占比: {stats['high_loss_ratio']:.1%}")
    return df


if __name__ == "__main__":
    main()
