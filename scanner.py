"""
scanner.py — Core scan logic for A股扫描器.
Fetches daily OHLCV via yfinance, runs LDZN/MABS/BS indicators,
aggregates signals: 2+ buy → BUY, 2+ sell → SELL, else no signal.
"""
from __future__ import annotations
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd
import yfinance as yf


def fetch_ohlcv(yf_symbol: str) -> pd.DataFrame | None:
    try:
        raw = yf.Ticker(yf_symbol).history(period="1y", interval="1d")
        if raw is None or raw.empty or len(raw) < 60:
            return None
        return pd.DataFrame({
            "open":   raw["Open"].values.astype(float),
            "high":   raw["High"].values.astype(float),
            "low":    raw["Low"].values.astype(float),
            "close":  raw["Close"].values.astype(float),
            "volume": raw["Volume"].values.astype(float),
        })
    except Exception:
        return None


def validate_stock(code: str) -> str | None:
    """
    Given a 6-digit A-share code, try .SS then .SZ.
    Returns the working yf_symbol or None if invalid.
    """
    for suffix in [".SS", ".SZ"]:
        sym = code + suffix
        try:
            raw = yf.Ticker(sym).history(period="5d", interval="1d")
            if raw is not None and not raw.empty:
                return sym
        except Exception:
            continue
    return None


def scan_stock(code: str, yf_symbol: str) -> dict:
    """
    Run all indicators on one stock.
    Returns: {"code": str, "error": bool, "result": "BUY"|"SELL"|None, "close": float|None}
    """
    from indicators import ldzn, mabs, bs

    df = fetch_ohlcv(yf_symbol)
    if df is None:
        return {"code": code, "error": True, "result": None, "close": None}

    try:
        last_ldzn = ldzn.compute(df).iloc[-1]
        last_mabs = mabs.compute(df).iloc[-1]
        last_bs   = bs.compute(df).iloc[-1]
    except Exception:
        return {"code": code, "error": True, "result": None, "close": None}

    buy_count = sum([
        bool(last_ldzn.get("RED_DIAMOND",        False)),
        bool(last_ldzn.get("YELLOW_DIAMOND",      False)),
        bool(last_mabs.get("MABS_BOTTOM_STRONG",  False)),
        bool(last_mabs.get("MABS_BOTTOM_WEAK",    False)),
        bool(last_bs.get("BS_BUY",                False)),
    ])
    sell_count = sum([
        bool(last_ldzn.get("GREEN_DIAMOND",       False)),
        bool(last_ldzn.get("BLUE_DIAMOND",        False)),
        bool(last_mabs.get("MABS_SELL_STRONG",    False)),
        bool(last_mabs.get("MABS_SELL_WEAK",      False)),
        bool(last_bs.get("BS_SELL",               False)),
    ])

    if buy_count >= 2 and sell_count < 2:
        result = "BUY"
    elif sell_count >= 2 and buy_count < 2:
        result = "SELL"
    else:
        result = None

    close_val = float(df["close"].iloc[-1])
    return {"code": code, "error": False, "result": result, "close": round(close_val, 2)}
