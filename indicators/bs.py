"""
BS — 买卖 (Buy/Sell) ZIG-ZAG Reversal Indicator

Single-level ZIG-ZAG reversal system with a forecasted weighted-price line (B).

Signals:
  - 买点 / BS_BUY  (green 买): ZIG(3, M) turning up  — structural low formed
  - 卖点 / BS_SELL (red   卖): ZIG(3, M) turning down — structural high formed

Auxiliary lines:
  - MM  : weighted price  = (3*close + 2*open + high + low) / 7
  - B   : FORCAST(WMA(MM, 3), 5) — 5-bar linear-regression forecast of WMA(MM,3)
          Used as a trend bias: price > B ⇒ bullish bias, price < B ⇒ bearish.

Parameters (match Moomoo defaults):
  M = 6    ZIG reversal sensitivity (%)
  N = 13   (reserved — not used in base formula, kept for parity)
  K = 60   (reserved — not used in base formula, kept for parity)
"""
import numpy as np
import pandas as pd
from core.ta import WMA, REF, ZIG


# ─── Default parameters ──────────────────────────────────────────────────────
DEFAULT_M = 6
DEFAULT_N = 13
DEFAULT_K = 60


# ─── Helper: FORCAST ─────────────────────────────────────────────────────────

def FORCAST(series: pd.Series, n: int) -> pd.Series:
    """
    N-period linear regression value at the current bar.

    Equivalent to TDX/Moomoo FORCAST(X, N): fits a least-squares line through
    the last N values and returns the value of that line at the most-recent bar.
    This is the same as LINEARREG in most TA libraries.
    """
    n = max(2, int(n))
    result = pd.Series(np.nan, index=series.index, dtype=float)
    vals = series.values.astype(float)
    x = np.arange(n, dtype=float)

    for i in range(n - 1, len(vals)):
        window = vals[i - n + 1: i + 1]
        if np.isnan(window).any():
            continue
        slope, intercept = np.polyfit(x, window, 1)
        result.iloc[i] = slope * (n - 1) + intercept  # value at last bar

    return result


# ─── TR helper (true range) ──────────────────────────────────────────────────

def _true_range(df: pd.DataFrame) -> pd.Series:
    close_prev = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - close_prev).abs(),
            (df["low"]  - close_prev).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr


# ─── Main compute ─────────────────────────────────────────────────────────────

def compute(df: pd.DataFrame, M: int = DEFAULT_M, N: int = DEFAULT_N, K: int = DEFAULT_K) -> pd.DataFrame:
    """Compute all BS columns and add them to a copy of df."""
    out = df.copy()

    close = out["close"]
    open_ = out["open"]
    high  = out["high"]
    low   = out["low"]

    # ── ZIG-ZAG reversals ────────────────────────────────────────────────────
    zig = ZIG(close, high, low, 3, M)

    zig_1 = REF(zig, 1).fillna(0)
    zig_2 = REF(zig, 2).fillna(0)
    zig_3 = REF(zig, 3).fillna(0)

    # 买点: ZIG turned up (was declining or flat, now rising)
    buy_cond  = (zig > zig_1) & (zig_1 <= zig_2) & (zig_2 <= zig_3)
    # 卖点: ZIG turned down
    sell_cond = (zig < zig_1) & (zig_1 >= zig_2) & (zig_2 >= zig_3)

    out["BS_BUY"]  = buy_cond
    out["BS_SELL"] = sell_cond

    out["bs_zig"]   = zig
    out["bs_zig_1"] = zig_1

    # ── Weighted price (MM) ──────────────────────────────────────────────────
    mm = (3 * close + 2 * open_ + high + low) / 7.0
    out["bs_mm"] = mm

    # ── B line: FORCAST(WMA(MM, 3), 5) ──────────────────────────────────────
    wma_mm = WMA(mm, 3)
    b_line = FORCAST(wma_mm, 5)
    out["bs_B"] = b_line

    # ── Derived context features ─────────────────────────────────────────────
    b_prev          = REF(b_line, 1)
    out["bs_B_slope"]   = (b_line - b_prev) / b_prev.replace(0, 1e-9) * 100  # % change
    out["bs_above_B"]   = (close > b_line).astype(float)
    out["bs_B_bullish"] = out["bs_B_slope"] > 0
    out["bs_B_bearish"] = out["bs_B_slope"] < 0

    return out


# ─── Signal definitions ───────────────────────────────────────────────────────

ALERT_SIGNALS = {
    "BS_BUY": {
        "column": "BS_BUY",
        "direction": "BUY",
        "emoji": "🟢",
        "description": "BS Buy Point — ZIG structural low, 买",
    },
    "BS_SELL": {
        "column": "BS_SELL",
        "direction": "SELL",
        "emoji": "🔴",
        "description": "BS Sell Point — ZIG structural high, 卖",
    },
}

ACTIVE_ALERTS = ["BS_BUY", "BS_SELL"]


def get_signals(df: pd.DataFrame) -> list[dict]:
    """Check last COMPLETED bar for signals (iloc[-2], not the in-progress bar)."""
    signals = []
    if len(df) < 2:
        return signals
    last = df.iloc[-2]

    for name in ACTIVE_ALERTS:
        sig = ALERT_SIGNALS[name]
        if last.get(sig["column"], False):
            b_slope   = round(float(last.get("bs_B_slope",   0)), 4)
            above_b   = bool(last.get("bs_above_B", False))
            b_bullish = bool(last.get("bs_B_bullish", False))

            context = {
                "signal":      name,
                "direction":   sig["direction"],
                "emoji":       sig["emoji"],
                "description": sig["description"],
                "close":       last["close"],
                "volume":      last["volume"],
                "strength":    1,
                "points":      1,
                # B-line context
                "bs_B_slope":  b_slope,
                "bs_above_B":  above_b,
                "bs_B_trend":  "BULL" if b_bullish else "BEAR",
                # Compatibility fields
                "hma_state":   "NEUTRAL",
                "trend":       "UP" if sig["direction"] == "BUY" else "DOWN",
            }
            signals.append(context)

    return signals


def get_signals_completed(df: pd.DataFrame) -> list[dict]:
    """Push-mode: use iloc[-1] since this IS the completed bar."""
    if len(df) < 2:
        return []
    dummy = df.iloc[-1:].copy()
    df_ext = pd.concat([df, dummy], ignore_index=True)
    return get_signals(df_ext)
