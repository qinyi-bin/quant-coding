"""A股策略模板（backtrader）。

执行模型：T 日收盘计算信号 → T+1 日开盘成交（cheat_on_open），天然满足 T+1 制度；
成交时校验一字涨停不可买入 / 一字跌停不可卖出；最小成交单位 100 股。

情绪策略使用 data.senti 线（已在数据装配阶段按 T-1 可观测约束对齐，无未来函数）。
"""
from __future__ import annotations

import backtrader as bt


class SentiPandasData(bt.feeds.PandasData):
    """附带日频情绪因子线的行情数据。senti 为 NaN 表示当日无可观测情绪。"""

    lines = ("senti",)
    params = (("senti", -1),)


class AShareBase(bt.Strategy):
    """A股基础策略：信号在 next() 计算，订单在 next_open() 提交（开盘成交）。"""

    params = (
        ("limit_pct", 0.10),   # 涨跌停幅度（主板10%/创业板科创板20%/ST 5%）
        ("order_pct", 0.95),   # 单次开仓使用现金比例
    )

    def __init__(self):
        self._pending = 0  # 1=买, -1=卖, 0=无

    # ---- 子类实现：返回 1/-1/0 ----
    def signal(self) -> int:
        raise NotImplementedError

    def next(self):
        self._pending = self.signal()

    def _is_limit_locked(self, direction: int) -> bool:
        """一字涨停无法买入 / 一字跌停无法卖出（以开盘价相对昨收判断）。"""
        d = self.data
        if len(d) < 2:
            return False
        prev_close = d.close[-1]
        limit_up = round(prev_close * (1 + self.p.limit_pct), 2)
        limit_dn = round(prev_close * (1 - self.p.limit_pct), 2)
        if direction > 0 and d.open[0] >= limit_up and d.low[0] >= limit_up - 1e-6:
            return True
        if direction < 0 and d.open[0] <= limit_dn and d.high[0] <= limit_dn + 1e-6:
            return True
        return False

    def next_open(self):
        sig, self._pending = self._pending, 0
        if sig == 0:
            return
        if self._is_limit_locked(sig):
            return  # 涨跌停封板，放弃本次成交
        if sig > 0 and not self.position:
            price = self.data.open[0]
            size = int(self.broker.getcash() * self.p.order_pct / price / 100) * 100
            if size >= 100:
                self.buy(size=size)
        elif sig < 0 and self.position:
            self.sell(size=self.position.size)


class DualMA(AShareBase):
    """双均线：金叉买入，死叉卖出。"""

    params = (("fast", 10), ("slow", 30))

    def __init__(self):
        super().__init__()
        self.fast_ma = bt.ind.SMA(self.data.close, period=self.p.fast)
        self.slow_ma = bt.ind.SMA(self.data.close, period=self.p.slow)
        self.cross = bt.ind.CrossOver(self.fast_ma, self.slow_ma)

    def signal(self) -> int:
        if self.cross[0] > 0:
            return 1
        if self.cross[0] < 0:
            return -1
        return 0


class Momentum(AShareBase):
    """动量：近 lookback 日收益超过阈值买入，跌破负阈值卖出。"""

    params = (("lookback", 20), ("buy_thresh", 0.05), ("sell_thresh", -0.05))

    def signal(self) -> int:
        if len(self.data) <= self.p.lookback:
            return 0
        ret = self.data.close[0] / self.data.close[-self.p.lookback] - 1
        if ret >= self.p.buy_thresh:
            return 1
        if ret <= self.p.sell_thresh:
            return -1
        return 0


class SentimentGate(DualMA):
    """情绪门控双均线：仅当 T-1 可观测情绪分 >= senti_min 时允许开仓；
    情绪跌破 senti_exit 时强制离场。"""

    params = (("senti_min", 10.0), ("senti_exit", -30.0))

    def signal(self) -> int:
        base = super().signal()
        senti = self.data.senti[0]
        has_senti = senti == senti  # 非 NaN
        if has_senti and senti <= self.p.senti_exit and self.position:
            return -1
        if base > 0:
            if not has_senti or senti < self.p.senti_min:
                return 0  # 情绪不达标或不可观测，放弃开仓
            return 1
        return base


class SentimentBoost(AShareBase):
    """情绪增强：动量信号开仓，仓位比例随情绪分线性调节（50%~100%）。"""

    params = (("lookback", 20), ("buy_thresh", 0.03), ("sell_thresh", -0.05))

    def signal(self) -> int:
        if len(self.data) <= self.p.lookback:
            return 0
        ret = self.data.close[0] / self.data.close[-self.p.lookback] - 1
        if ret >= self.p.buy_thresh:
            return 1
        if ret <= self.p.sell_thresh:
            return -1
        return 0

    def next_open(self):
        senti = self.data.senti[0]
        if senti == senti:  # 非 NaN：情绪 -100~+100 映射到仓位 0.5~1.0
            self.p.order_pct = 0.5 + (senti + 100) / 400
        else:
            self.p.order_pct = 0.5
        super().next_open()


# 策略注册表：LLM 只能从这里选择模板并生成白名单内的参数（不执行任意代码）
STRATEGY_REGISTRY: dict[str, dict] = {
    "dual_ma": {
        "cls": DualMA, "label": "双均线",
        "needs_sentiment": False,
        "param_space": {"fast": (3, 60, int), "slow": (10, 250, int)},
    },
    "momentum": {
        "cls": Momentum, "label": "动量",
        "needs_sentiment": False,
        "param_space": {"lookback": (5, 120, int),
                        "buy_thresh": (0.0, 0.5, float), "sell_thresh": (-0.5, 0.0, float)},
    },
    "sentiment_gate": {
        "cls": SentimentGate, "label": "情绪门控双均线",
        "needs_sentiment": True,
        "param_space": {"fast": (3, 60, int), "slow": (10, 250, int),
                        "senti_min": (-100, 100, float), "senti_exit": (-100, 0, float)},
    },
    "sentiment_boost": {
        "cls": SentimentBoost, "label": "情绪增强动量",
        "needs_sentiment": True,
        "param_space": {"lookback": (5, 120, int),
                        "buy_thresh": (0.0, 0.5, float), "sell_thresh": (-0.5, 0.0, float)},
    },
}


def validate_params(strategy: str, params: dict) -> dict:
    """校验并裁剪参数到白名单空间，拒绝未知参数。"""
    spec = STRATEGY_REGISTRY.get(strategy)
    if not spec:
        raise ValueError(f"未知策略: {strategy}，可选: {list(STRATEGY_REGISTRY)}")
    out = {}
    for k, v in (params or {}).items():
        if k not in spec["param_space"]:
            raise ValueError(f"策略 {strategy} 不接受参数 {k}")
        lo, hi, typ = spec["param_space"][k]
        v = typ(v)
        out[k] = max(lo, min(hi, v))
    if strategy in ("dual_ma", "sentiment_gate"):
        fast = out.get("fast", 10)
        slow = out.get("slow", 30)
        if fast >= slow:
            raise ValueError(f"fast({fast}) 必须小于 slow({slow})")
    return out
