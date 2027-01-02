"""Deterministic grid backtest workload. No model-generated code is executed.

The baseline recomputes indicator series for every grid config. Candidates may
cache indicator series (`cache`) or share them inside config blocks (`batch`).
The primary metric is `indicator_ops`: window-element reads during SMA
computation, counted deterministically and independent of host load.
"""
import csv
import hashlib
import io
import math
import random
from collections import OrderedDict
from statistics import median
from time import perf_counter_ns

from common import module_root, write_json

INITIAL_CASH = 100000.0
FEE_RATE = 0.001
BARS = 1024
DATA_SEED = 20260101

FAST_WINDOWS = (5, 10, 20)
SLOW_WINDOWS = (30, 60)
WINDOWS = (5, 10, 20, 30, 60)
CONFIGS = [
    {"key": f"sma{fast}_sma{slow}_{rule}", "fast": fast, "slow": slow, "rule": rule}
    for rule in ("A", "B")
    for fast in FAST_WINDOWS
    for slow in SLOW_WINDOWS
]
ALLOWED = {"cache": (16, 2), "batch": (6, 1)}
CSV_HEADER = ("bar", "open", "high", "low", "close", "volume")


def data_path() -> str:
    return module_root() + "/data/ohlcv_1024.csv"


def generate_ohlcv(n: int = BARS, seed: int = DATA_SEED):
    rng = random.Random(seed)
    rows = []
    prev_close = 100.0
    for bar in range(n):
        drift = 0.0006 * math.sin(bar / 55.0) + 0.00005
        ret = drift + 0.012 * rng.gauss(0.0, 1.0)
        gap = 0.002 * rng.gauss(0.0, 1.0)
        open_p = max(1.0, prev_close * (1.0 + gap))
        close_p = max(1.0, prev_close * math.exp(ret))
        high_p = max(open_p, close_p) * (1.0 + abs(rng.gauss(0.0, 0.003)))
        low_p = min(open_p, close_p) * (1.0 - abs(rng.gauss(0.0, 0.003)))
        volume = int(100000 + 50000 * abs(rng.gauss(0.0, 1.0)))
        row = {
            "bar": bar,
            "open": round(open_p, 4),
            "high": round(high_p, 4),
            "low": round(low_p, 4),
            "close": round(close_p, 4),
            "volume": volume,
        }
        rows.append(row)
        prev_close = row["close"]
    return rows


def dataset_csv_text(rows) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for row in rows:
        writer.writerow([
            row["bar"],
            f"{row['open']:.4f}",
            f"{row['high']:.4f}",
            f"{row['low']:.4f}",
            f"{row['close']:.4f}",
            row["volume"],
        ])
    return buf.getvalue()


def load_dataset() -> dict:
    path = data_path()
    raw = open(path, "rb").read()
    text = raw.decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("empty dataset")
    return {
        "opens": [float(row["open"]) for row in rows],
        "closes": [float(row["close"]) for row in rows],
        "data_sha256": hashlib.sha256(raw).hexdigest(),
    }


class Counter:
    def __init__(self):
        self.ops = 0
        self.series_computes = 0
        self.cache_hits = 0
        self.cache_misses = 0
        self.blocks = 0
        self.configs = 0


def compute_sma(closes, window: int, counter: Counter):
    n = len(closes)
    out = [None] * n
    if window <= n:
        for i in range(window - 1, n):
            counter.ops += window
            out[i] = sum(closes[i - window + 1:i + 1]) / window
    counter.series_computes += 1
    return out


def backtest(opens, closes, fast, slow, rule: str) -> dict:
    n = len(closes)
    positions = [0] * n
    trades = []
    cash = INITIAL_CASH
    shares = 0.0
    equity_curve = []
    pos = 0
    for t in range(n):
        target = 0
        if t >= 1:
            f, s, c = fast[t - 1], slow[t - 1], closes[t - 1]
            if f is not None and s is not None:
                if rule == "A":
                    target = 1 if f > s else 0
                else:
                    target = 1 if (f > s and c > s) else 0
        if target != pos:
            price = opens[t]
            if target == 1:
                qty = cash / (price * (1.0 + FEE_RATE))
                fee = qty * price * FEE_RATE
                cash -= qty * price + fee
                shares = qty
                trades.append({"bar": t, "side": "buy", "price": price, "qty": qty, "fee": fee})
            else:
                qty = shares
                proceeds = qty * price
                fee = proceeds * FEE_RATE
                cash += proceeds - fee
                shares = 0.0
                trades.append({"bar": t, "side": "sell", "price": price, "qty": qty, "fee": fee})
            pos = target
        positions[t] = pos
        equity_curve.append(cash + shares * closes[t])
    peak = -math.inf
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    return {
        "positions": positions,
        "trades": trades,
        "final_equity": equity_curve[-1] if equity_curve else INITIAL_CASH,
        "max_drawdown": max_drawdown,
        "trade_count": len(trades),
    }


def _unique_windows(configs) -> list:
    windows = set()
    for cfg in configs:
        windows.add(cfg["fast"])
        windows.add(cfg["slow"])
    return sorted(windows)


def run_grid(dataset, candidate: str = "baseline", parameter: int = 0):
    opens, closes = dataset["opens"], dataset["closes"]
    counter = Counter()
    outputs = {}

    def evaluate(configs, series_by_window):
        for cfg in configs:
            outputs[cfg["key"]] = backtest(
                opens, closes, series_by_window[cfg["fast"]], series_by_window[cfg["slow"]], cfg["rule"]
            )

    if candidate == "baseline":
        for cfg in CONFIGS:
            series = {}
            for window in (cfg["fast"], cfg["slow"]):
                if window not in series:
                    series[window] = compute_sma(closes, window, counter)
            evaluate([cfg], series)
    elif candidate == "cache" and parameter in ALLOWED["cache"]:
        cache = OrderedDict()

        def get_series(window):
            if window in cache:
                cache.move_to_end(window)
                counter.cache_hits += 1
                return cache[window]
            counter.cache_misses += 1
            series = compute_sma(closes, window, counter)
            cache[window] = series
            if len(cache) > parameter:
                cache.popitem(last=False)
            return series

        for cfg in CONFIGS:
            series = {w: get_series(w) for w in (cfg["fast"], cfg["slow"])}
            evaluate([cfg], series)
    elif candidate == "batch" and parameter in ALLOWED["batch"]:
        for start in range(0, len(CONFIGS), parameter):
            block = CONFIGS[start:start + parameter]
            counter.blocks += 1
            series = {}
            for window in _unique_windows(block):
                counter.cache_misses += 1
                series[window] = compute_sma(closes, window, counter)
            evaluate(block, series)
    else:
        raise ValueError(f"unsupported grid strategy: {candidate}/{parameter}")
    counter.configs = len(CONFIGS)
    return outputs, counter


def compare_outputs(base: dict, cand: dict, tol: float = 1e-9):
    diffs = []
    max_abs = 0.0
    if base["positions"] != cand["positions"]:
        diffs.append("positions")
    if base["trade_count"] != cand["trade_count"]:
        diffs.append("trade_count")
    if len(base["trades"]) != len(cand["trades"]):
        diffs.append("trade_len")
    else:
        for i, (b, c) in enumerate(zip(base["trades"], cand["trades"])):
            if b["bar"] != c["bar"] or b["side"] != c["side"]:
                diffs.append(f"trade[{i}]")
                break
            for field in ("price", "qty", "fee"):
                diff = abs(b[field] - c[field])
                max_abs = max(max_abs, diff)
                if diff > tol:
                    diffs.append(f"trade[{i}].{field}")
                    break
    for field in ("final_equity", "max_drawdown"):
        diff = abs(base[field] - cand[field])
        max_abs = max(max_abs, diff)
        if diff > tol:
            diffs.append(field)
    return diffs, max_abs


def edge_datasets(full: dict) -> dict:
    n = len(full["closes"])
    short = min(40, n)
    flat_opens = [100.0] * 100
    flat_closes = [100.0] * 100
    up_closes = [100.0 + 0.4 * i for i in range(100)]
    up_opens = [value - 0.1 for value in up_closes]
    gap_opens = []
    gap_closes = []
    for i in range(100):
        base = 100.0 + 0.2 * i
        if i >= 50:
            base *= 1.1
        gap_closes.append(base)
        gap_opens.append(base - 0.1)
    return {
        "empty": {"opens": [], "closes": []},
        "single_bar": {"opens": [100.0], "closes": [100.0]},
        "short_40": {"opens": full["opens"][:short], "closes": full["closes"][:short]},
        "monotonic_up": {"opens": up_opens, "closes": up_closes},
        "flat": {"opens": flat_opens, "closes": flat_closes},
        "gap": {"opens": gap_opens, "closes": gap_closes},
    }


def measure(dataset, candidate: str = "baseline", parameter: int = 0, iterations: int = 31) -> dict:
    samples = []
    counter = None
    for _ in range(iterations):
        start = perf_counter_ns()
        _, current = run_grid(dataset, candidate, parameter)
        samples.append(perf_counter_ns() - start)
        counter = current
    return {
        "strategy": "baseline" if candidate == "baseline" else candidate,
        "parameter": parameter,
        "configs": counter.configs,
        "indicator_ops": counter.ops,
        "series_computes": counter.series_computes,
        "cache_hits": counter.cache_hits,
        "cache_misses": counter.cache_misses,
        "blocks": counter.blocks,
        "median_ms": round(median(samples) / 1e6, 4),
        "iterations": iterations,
    }


if __name__ == "__main__":
    unique = _unique_windows(CONFIGS)
    write_json("profile.json", {
        "ok": True,
        "bars": BARS,
        "configs": len(CONFIGS),
        "unique_series": len(unique),
        "windows": unique,
        "series_accesses": len(CONFIGS) * 2,
        "cost_by_window": {
            str(w): (max(BARS - w + 1, 0)) * w for w in unique
        },
        "strategies": {
            "cache": "parameter = indicator series LRU capacity",
            "batch": "parameter = config deduplication block size",
        },
    })
