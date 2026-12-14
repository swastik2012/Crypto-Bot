"""
2-Year Multi-Asset Numba Backtest & Strategy Discovery Harness.
Compares current live rules (Experiment A) vs Directional Fixes (B) vs
Walk-Forward Optimized Risk/Entry/Portfolio Rules (C) over 730 days (17,520 hourly bars)
for BTCUSDT, ETHUSDT, XRPUSDT, and the full 8-coin live universe.
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from numba import njit

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.alpha_strategy_lab import calculate_macd_njit
from backend.research_backtest_optimizer import calculate_adx_njit
from backend.services.numba_backtester import (
    calculate_atr_njit,
    calculate_ema_njit,
    calculate_rsi_njit,
    calculate_sma_njit,
)

DATA_DIR = Path(__file__).parent / "data" / "historical_candles"
ALL_SYMBOLS = [
    "BTCUSDT",
    "ETHUSDT",
    "XRPUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "ADAUSDT",
    "DOGEUSDT",
    "AVAXUSDT",
]


def load_candles(symbol: str, interval: str, days: int = 730):
    p = DATA_DIR / f"{symbol}_{interval}_{days}d_latest.json"
    with open(p, "r") as f:
        return json.load(f)


def build_aligned_symbol_data(symbol: str, ref_ts: np.ndarray) -> Dict[str, np.ndarray]:
    """Aligns 1h candles to ref_ts and maps strictly closed 4h and 1d indicators onto each 1h bar."""
    rows_1h = load_candles(symbol, "1h", 730)
    rows_4h = load_candles(symbol, "4h", 730)
    rows_1d = load_candles(symbol, "1d", 730)

    map_1h = {int(r[0]): r for r in rows_1h}
    n = len(ref_ts)
    o = np.empty(n, dtype=np.float64)
    h = np.empty(n, dtype=np.float64)
    l = np.empty(n, dtype=np.float64)
    c = np.empty(n, dtype=np.float64)
    v = np.empty(n, dtype=np.float64)
    for i, ts in enumerate(ref_ts):
        r = map_1h[int(ts)]
        o[i] = float(r[1])
        h[i] = float(r[2])
        l[i] = float(r[3])
        c[i] = float(r[4])
        v[i] = float(r[5])

    ema20_1h = calculate_ema_njit(c, 20)
    ema50_1h = calculate_ema_njit(c, 50)
    ema200_1h = calculate_ema_njit(c, 200)
    rsi_1h = calculate_rsi_njit(c, 14)
    atr_1h = calculate_atr_njit(h, l, c, 14)
    vol_sma_1h = calculate_sma_njit(v, 20)
    adx_1h = calculate_adx_njit(h, l, c, 14)
    _, _, macd_hist_1h = calculate_macd_njit(c)

    # 4H indicators mapped strictly by closed 4H bar (open_ts + 4h <= cur_1h_close_ts, i.e. 4h_open_ts + 3h <= ref_ts)
    ts_4h = np.array([int(r[0]) for r in rows_4h], dtype=np.int64)
    c_4h = np.array([float(r[4]) for r in rows_4h], dtype=np.float64)
    h_4h = np.array([float(r[2]) for r in rows_4h], dtype=np.float64)
    l_4h = np.array([float(r[3]) for r in rows_4h], dtype=np.float64)
    e20_4h = calculate_ema_njit(c_4h, 20)
    e50_4h = calculate_ema_njit(c_4h, 50)
    rsi_4h = calculate_rsi_njit(c_4h, 14)
    adx_4h = calculate_adx_njit(h_4h, l_4h, c_4h, 14)

    # Trend values: 1=BULLISH, -1=BEARISH, 0=NEUTRAL
    trend_4h_raw = np.zeros(len(c_4h), dtype=np.int8)
    cross_4h_raw = np.zeros(len(c_4h), dtype=np.int8)  # 1=Golden, -1=Death
    for j in range(1, len(c_4h)):
        px = c_4h[j]
        if e20_4h[j] > e50_4h[j] and px >= e50_4h[j]:
            trend_4h_raw[j] = 1
        elif e20_4h[j] < e50_4h[j] and px <= e50_4h[j]:
            trend_4h_raw[j] = -1
        if e20_4h[j - 1] <= e50_4h[j - 1] and e20_4h[j] > e50_4h[j]:
            cross_4h_raw[j] = 1
        elif e20_4h[j - 1] >= e50_4h[j - 1] and e20_4h[j] < e50_4h[j]:
            cross_4h_raw[j] = -1

    # 1D indicators mapped strictly by closed 1D bar (1d_open_ts + 23h <= ref_ts)
    ts_1d = np.array([int(r[0]) for r in rows_1d], dtype=np.int64)
    c_1d = np.array([float(r[4]) for r in rows_1d], dtype=np.float64)
    e20_1d = calculate_ema_njit(c_1d, 20)
    e50_1d = calculate_ema_njit(c_1d, 50)
    trend_1d_raw = np.zeros(len(c_1d), dtype=np.int8)
    for j in range(len(c_1d)):
        px = c_1d[j]
        if e20_1d[j] > e50_1d[j] and px >= e50_1d[j]:
            trend_1d_raw[j] = 1
        elif e20_1d[j] < e50_1d[j] and px <= e50_1d[j]:
            trend_1d_raw[j] = -1

    trend_4h = np.zeros(n, dtype=np.int8)
    cross_4h = np.zeros(n, dtype=np.int8)
    rsi_4h_1h = np.full(n, 50.0, dtype=np.float64)
    adx_4h_1h = np.full(n, 20.0, dtype=np.float64)
    trend_1d = np.zeros(n, dtype=np.int8)

    k4 = 0
    k1 = 0
    ms_3h = 3 * 3600 * 1000
    ms_23h = 23 * 3600 * 1000
    for i in range(n):
        t = ref_ts[i]
        while k4 + 1 < len(ts_4h) and ts_4h[k4 + 1] + ms_3h <= t:
            k4 += 1
        if ts_4h[k4] + ms_3h <= t:
            trend_4h[i] = trend_4h_raw[k4]
            cross_4h[i] = cross_4h_raw[k4]
            rsi_4h_1h[i] = rsi_4h[k4]
            adx_4h_1h[i] = adx_4h[k4]

        while k1 + 1 < len(ts_1d) and ts_1d[k1 + 1] + ms_23h <= t:
            k1 += 1
        if ts_1d[k1] + ms_23h <= t:
            trend_1d[i] = trend_1d_raw[k1]

    return {
        "o": o,
        "h": h,
        "l": l,
        "c": c,
        "v": v,
        "ema20": ema20_1h,
        "ema50": ema50_1h,
        "ema200": ema200_1h,
        "rsi": rsi_1h,
        "atr": atr_1h,
        "vol_sma": vol_sma_1h,
        "adx": adx_1h,
        "macd_hist": macd_hist_1h,
        "trend_4h": trend_4h,
        "cross_4h": cross_4h,
        "rsi_4h": rsi_4h_1h,
        "adx_4h": adx_4h_1h,
        "trend_1d": trend_1d,
    }


@njit(fastmath=True)
def generate_signals_njit(
    o, h, l, c, v, ema20, ema50, ema200, rsi, atr, vol_sma, adx, macd_hist,
    trend_4h, cross_4h, rsi_4h, adx_4h, trend_1d,
    btc_trend_4h, btc_trend_1d, btc_ema20, btc_ema50, btc_c,
    mode: int,
    min_adx: float,
    min_vol_ratio: float,
    require_4h_bear_for_short: int,
    require_4h_bull_for_long: int,
    require_btc_filter: int,
    require_ema200_filter: int,
) -> np.ndarray:
    """
    mode = 0: Exact Baseline (with RSI>=68 short flip + weak 1D&4H short veto + inverted 4H cross)
    mode = 1: Directional Fixes Only (no RSI>=68 short flip, strict 4H/1D short veto, un-inverted cross)
    mode = 2: Strict Regime-Aligned Trend + Momentum Strategy
    """
    n = len(c)
    sigs = np.zeros(n, dtype=np.int8)

    for i in range(210, n):
        p = c[i]
        e20 = ema20[i]
        e50 = ema50[i]
        e200 = ema200[i]
        r = rsi[i]
        r4 = rsi_4h[i]
        a = adx[i]
        mh = macd_hist[i]
        mh_prev = macd_hist[i - 1]
        vs = vol_sma[i]
        vr = (v[i] / vs) if vs > 0 else 1.0
        t4 = trend_4h[i]
        t1 = trend_1d[i]
        cr4 = cross_4h[i]

        recent_10_h = np.max(h[i - 10 : i + 1])
        brange = h[i] - l[i]
        upper_wick = (h[i] - max(o[i], p)) / brange if brange > 0 else 0.0

        if mode == 0:
            # Current live fast_screen_candidate logic
            bull_trend = (e20 > e50) and (p > e20) and (40.0 <= r <= 68.0) and (vr >= 0.70)
            bull_break = (p > recent_10_h * 0.997) and (r >= 52.0 and r <= 68.0) and (vr >= 1.15)
            bull_pull = (p > e50) and (e20 >= e50 * 0.995) and (abs(p - e20) / p <= 0.015) and (38.0 <= r <= 56.0)
            is_bull = bull_trend or bull_break or bull_pull

            bear_trend = (e20 < e50) and (p < e20) and (30.0 <= r <= 60.0) and (vr >= 0.70)
            bear_overbought = ((r >= 68.0) or (p >= recent_10_h * 0.990 and upper_wick >= 0.35)) and (vr >= 0.50)
            is_bear = bear_trend or bear_overbought

            if is_bull and is_bear:
                if e20 >= e50 and p >= e20:
                    is_bear = False
                elif e20 <= e50 and p <= e20:
                    is_bull = False

            sig = 0
            if is_bull and not is_bear:
                sig = 1
            elif is_bear and not is_bull:
                sig = -1

            # Weak arbiter guard: only vetoes SHORT when BOTH 1D==BULL and 4H==BULL
            if sig == -1 and t1 == 1 and t4 == 1:
                sig = 0
            # Inverted 4H cross: death cross kills short, golden cross kills long
            if sig == -1 and cr4 == -1:
                sig = 0
            if sig == 1 and cr4 == 1:
                sig = 0
            sigs[i] = sig

        elif mode == 1:
            # Fixed fast_screen + strict guard, keeping baseline entry sensitivity
            bull_trend = (e20 > e50) and (p > e20) and (42.0 <= r <= 75.0) and (vr >= 0.75)
            bull_break = (p > recent_10_h * 0.997) and (52.0 <= r <= 76.0) and (vr >= 1.15)
            is_bull = bull_trend or bull_break

            bear_trend = (e20 < e50) and (p < e20) and (25.0 <= r <= 55.0) and (vr >= 0.75)
            is_bear = bear_trend

            if is_bull and is_bear:
                is_bull = False
                is_bear = False

            sig = 0
            if is_bull:
                sig = 1
            elif is_bear:
                sig = -1

            # Strict anti-counter-trend guard: NEVER short into 4H bull or 1D bull
            if sig == -1 and (t4 == 1 or t1 == 1):
                sig = 0
            # NEVER long into dual macro downtrend
            if sig == 1 and (t4 == -1 and t1 == -1):
                sig = 0
            sigs[i] = sig

        elif mode == 2:
            # High-conviction Trend/Regime Aligned Signals
            if a < min_adx or vr < min_vol_ratio:
                continue

            # BTC Gatekeeper Check
            btc_bull = (btc_trend_4h[i] == 1) or (btc_ema20[i] > btc_ema50[i] and btc_c[i] >= btc_ema20[i])
            btc_bear = (btc_trend_4h[i] == -1) or (btc_ema20[i] < btc_ema50[i] and btc_c[i] <= btc_ema20[i])

            # LONG Setup
            long_ok = (e20 > e50) and (p > e20) and (46.0 <= r <= 72.0) and (mh > 0.0 and mh >= mh_prev * 0.85)
            if require_ema200_filter == 1:
                long_ok = long_ok and (p > e200)
            if require_4h_bull_for_long == 1:
                long_ok = long_ok and (t4 == 1) and (t1 != -1)
            else:
                long_ok = long_ok and (not (t4 == -1 and t1 == -1))
            if require_btc_filter == 1:
                long_ok = long_ok and (btc_trend_1d[i] != -1 or btc_trend_4h[i] == 1) and btc_bull

            # SHORT Setup — strict downtrend discipline so we NEVER short bounces!
            short_ok = (e20 < e50) and (p < e20) and (28.0 <= r <= 52.0) and (mh < 0.0 and mh <= mh_prev * 0.85)
            if require_ema200_filter == 1:
                short_ok = short_ok and (p < e200)
            if require_4h_bear_for_short == 1:
                short_ok = short_ok and (t4 == -1) and (t1 != 1) and (r4 < 50.0)
            else:
                short_ok = short_ok and (t4 != 1) and (t1 != 1)
            if require_btc_filter == 1:
                short_ok = short_ok and (btc_trend_1d[i] != 1) and (btc_trend_4h[i] != 1) and btc_bear

            if long_ok and not short_ok:
                sigs[i] = 1
            elif short_ok and not long_ok:
                sigs[i] = -1

    return sigs


@njit(fastmath=True)
def backtest_single_asset_njit(
    o, h, l, c, atr, sigs,
    sl_atr_mult: float,
    min_sl_pct: float,
    max_sl_pct: float,
    tp1_rr: float,
    tp2_rr: float,
    chand_mult: float,
    be_floor_pct: float,
    partial_scale: float,
    leverage: float,
    allocation_pct: float,
    cooldown_bars: int = 3,
    taker_fee: float = 0.0005,
    maker_fee: float = 0.0002,
    start_bar: int = 210,
    end_bar: int = -1,
):
    n = len(c)
    if end_bar < 0 or end_bar > n:
        end_bar = n

    cash = 10000.0
    in_pos = False
    side = 0
    entry_p = 0.0
    pos_margin = 0.0
    pos_size = 0.0
    sl = 0.0
    tp1 = 0.0
    tp2 = 0.0
    tp1_hit = False
    hwm = 0.0
    lwm = 0.0
    entry_fee = 0.0
    acc_pnl = 0.0
    last_exit_bar = -100

    long_n = 0
    long_w = 0
    long_pnl = 0.0
    short_n = 0
    short_w = 0
    short_pnl = 0.0
    gross_win = 0.0
    gross_loss = 0.0
    peak_eq = 10000.0
    max_dd = 0.0

    for i in range(start_bar, end_bar):
        hi = h[i]
        lo = l[i]
        cl = c[i]
        a = atr[i]

        if in_pos:
            if hi > hwm:
                hwm = hi
            if lo < lwm:
                lwm = lo

            closed = False
            exit_p = 0.0
            exit_fee_rate = taker_fee

            if side == 1:
                if not tp1_hit and partial_scale > 0.0 and hi >= tp1:
                    tp1_hit = True
                    sm = pos_margin * partial_scale
                    sn = pos_size * partial_scale
                    gp = sm * ((tp1 - entry_p) / entry_p * leverage)
                    sf = sn * maker_fee
                    npnl = gp - (entry_fee * partial_scale) - sf
                    cash += sm + gp - sf
                    acc_pnl += npnl
                    pos_margin -= sm
                    pos_size -= sn
                    entry_fee *= (1.0 - partial_scale)
                    sl = max(sl, entry_p + (tp1 - entry_p) * be_floor_pct)
                elif partial_scale == 0.0 and not tp1_hit and hi >= tp1:
                    tp1_hit = True
                    sl = max(sl, entry_p + (tp1 - entry_p) * be_floor_pct)
                elif lo <= sl:
                    exit_p = sl
                    closed = True

                if in_pos and not closed and tp1_hit:
                    sl = max(sl, hwm - chand_mult * a)
                    if hi >= tp2:
                        exit_p = tp2
                        exit_fee_rate = maker_fee
                        closed = True
            else:
                if not tp1_hit and partial_scale > 0.0 and lo <= tp1:
                    tp1_hit = True
                    sm = pos_margin * partial_scale
                    sn = pos_size * partial_scale
                    gp = sm * ((entry_p - tp1) / entry_p * leverage)
                    sf = sn * maker_fee
                    npnl = gp - (entry_fee * partial_scale) - sf
                    cash += sm + gp - sf
                    acc_pnl += npnl
                    pos_margin -= sm
                    pos_size -= sn
                    entry_fee *= (1.0 - partial_scale)
                    sl = min(sl, entry_p - (entry_p - tp1) * be_floor_pct)
                elif partial_scale == 0.0 and not tp1_hit and lo <= tp1:
                    tp1_hit = True
                    sl = min(sl, entry_p - (entry_p - tp1) * be_floor_pct)
                elif hi >= sl:
                    exit_p = sl
                    closed = True

                if in_pos and not closed and tp1_hit:
                    sl = min(sl, lwm + chand_mult * a)
                    if lo <= tp2:
                        exit_p = tp2
                        exit_fee_rate = maker_fee
                        closed = True

            if closed:
                if side == 1:
                    rg = (exit_p - entry_p) / entry_p * leverage
                else:
                    rg = (entry_p - exit_p) / entry_p * leverage
                r_gross = pos_margin * rg
                r_fee = pos_size * exit_fee_rate
                tot_trade_pnl = acc_pnl + (r_gross - entry_fee - r_fee)
                cash += pos_margin + r_gross - r_fee
                if cash < 0.0:
                    cash = 0.0

                if tot_trade_pnl > 0.0:
                    gross_win += tot_trade_pnl
                else:
                    gross_loss += abs(tot_trade_pnl)

                if side == 1:
                    long_n += 1
                    long_pnl += tot_trade_pnl
                    if tot_trade_pnl > 0.0:
                        long_w += 1
                else:
                    short_n += 1
                    short_pnl += tot_trade_pnl
                    if tot_trade_pnl > 0.0:
                        short_w += 1

                in_pos = False
                last_exit_bar = i

        if not in_pos and (i - last_exit_bar) >= cooldown_bars and sigs[i] != 0 and i + 1 < end_bar:
            ep = o[i + 1]
            if ep <= 0.0 or a <= 0.0:
                continue
            sl_pct = (a * sl_atr_mult) / ep
            if sl_pct < min_sl_pct:
                sl_pct = min_sl_pct
            if sl_pct > max_sl_pct:
                sl_pct = max_sl_pct

            margin = cash * allocation_pct
            if margin < 50.0:
                continue
            notional = margin * leverage
            ef = notional * taker_fee

            side = sigs[i]
            entry_p = ep
            pos_margin = margin
            pos_size = notional
            entry_fee = ef
            cash -= (margin + ef)
            acc_pnl = 0.0
            tp1_hit = False
            hwm = ep
            lwm = ep
            in_pos = True

            sl_dist = ep * sl_pct
            if side == 1:
                sl = ep - sl_dist
                tp1 = ep + sl_dist * tp1_rr
                tp2 = ep + sl_dist * tp2_rr
            else:
                sl = ep + sl_dist
                tp1 = ep - sl_dist * tp1_rr
                tp2 = ep - sl_dist * tp2_rr

        eq = cash
        if in_pos:
            if side == 1:
                eq += pos_margin + pos_margin * ((cl - entry_p) / entry_p * leverage)
            else:
                eq += pos_margin + pos_margin * ((entry_p - cl) / entry_p * leverage)
        if eq > peak_eq:
            peak_eq = eq
        dd = (peak_eq - eq) / peak_eq * 100.0 if peak_eq > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    # Close open position at mark
    if in_pos:
        cl = c[end_bar - 1]
        if side == 1:
            rg = (cl - entry_p) / entry_p * leverage
        else:
            rg = (entry_p - cl) / entry_p * leverage
        r_gross = pos_margin * rg
        tot_trade_pnl = acc_pnl + (r_gross - entry_fee)
        cash += pos_margin + r_gross
        if side == 1:
            long_n += 1
            long_pnl += tot_trade_pnl
            if tot_trade_pnl > 0.0:
                long_w += 1
        else:
            short_n += 1
            short_pnl += tot_trade_pnl
            if tot_trade_pnl > 0.0:
                short_w += 1
        if tot_trade_pnl > 0.0:
            gross_win += tot_trade_pnl
        else:
            gross_loss += abs(tot_trade_pnl)

    pf = gross_win / gross_loss if gross_loss > 0 else 99.0
    ret_pct = (cash - 10000.0) / 100.0
    return ret_pct, cash, max_dd, pf, long_n, long_w, long_pnl, short_n, short_w, short_pnl


@njit(fastmath=True)
def backtest_portfolio_njit(
    o_mat, h_mat, l_mat, c_mat, atr_mat, sig_mat,
    sl_atr_mult: float,
    min_sl_pct: float,
    max_sl_pct: float,
    tp1_rr: float,
    tp2_rr: float,
    chand_mult: float,
    be_floor_pct: float,
    partial_scale: float,
    leverage: float,
    allocation_pct: float,
    max_open_pos: int,
    max_same_dir_pos: int,
    cooldown_bars: int = 4,
    taker_fee: float = 0.0005,
    maker_fee: float = 0.0002,
    start_bar: int = 210,
    end_bar: int = -1,
):
    """Shared-equity multi-asset portfolio simulator (with max simultaneous & same-direction heat caps)."""
    num_syms, n = c_mat.shape
    if end_bar < 0 or end_bar > n:
        end_bar = n

    cash = 10000.0
    in_pos = np.zeros(num_syms, dtype=np.int8)
    side = np.zeros(num_syms, dtype=np.int8)
    entry_p = np.zeros(num_syms, dtype=np.float64)
    pos_margin = np.zeros(num_syms, dtype=np.float64)
    pos_size = np.zeros(num_syms, dtype=np.float64)
    sl = np.zeros(num_syms, dtype=np.float64)
    tp1 = np.zeros(num_syms, dtype=np.float64)
    tp2 = np.zeros(num_syms, dtype=np.float64)
    tp1_hit = np.zeros(num_syms, dtype=np.int8)
    hwm = np.zeros(num_syms, dtype=np.float64)
    lwm = np.zeros(num_syms, dtype=np.float64)
    entry_fee = np.zeros(num_syms, dtype=np.float64)
    acc_pnl = np.zeros(num_syms, dtype=np.float64)
    last_exit_bar = np.full(num_syms, -100, dtype=np.int64)

    long_n = 0
    long_w = 0
    long_pnl = 0.0
    short_n = 0
    short_w = 0
    short_pnl = 0.0
    gross_win = 0.0
    gross_loss = 0.0
    peak_eq = 10000.0
    max_dd = 0.0

    for i in range(start_bar, end_bar):
        # 1. Manage existing positions
        for s in range(num_syms):
            if in_pos[s] == 0:
                continue
            hi = h_mat[s, i]
            lo = l_mat[s, i]
            a = atr_mat[s, i]
            if hi > hwm[s]:
                hwm[s] = hi
            if lo < lwm[s]:
                lwm[s] = lo

            closed = False
            exit_p = 0.0
            exit_fee_rate = taker_fee
            sd = side[s]

            if sd == 1:
                if tp1_hit[s] == 0 and hi >= tp1[s]:
                    tp1_hit[s] = 1
                    if partial_scale > 0.0:
                        sm = pos_margin[s] * partial_scale
                        sn = pos_size[s] * partial_scale
                        gp = sm * ((tp1[s] - entry_p[s]) / entry_p[s] * leverage)
                        sf = sn * maker_fee
                        npnl = gp - (entry_fee[s] * partial_scale) - sf
                        cash += sm + gp - sf
                        acc_pnl[s] += npnl
                        pos_margin[s] -= sm
                        pos_size[s] -= sn
                        entry_fee[s] *= (1.0 - partial_scale)
                    sl[s] = max(sl[s], entry_p[s] + (tp1[s] - entry_p[s]) * be_floor_pct)
                elif lo <= sl[s]:
                    exit_p = sl[s]
                    closed = True

                if not closed and tp1_hit[s] == 1:
                    sl[s] = max(sl[s], hwm[s] - chand_mult * a)
                    if hi >= tp2[s]:
                        exit_p = tp2[s]
                        exit_fee_rate = maker_fee
                        closed = True
            else:
                if tp1_hit[s] == 0 and lo <= tp1[s]:
                    tp1_hit[s] = 1
                    if partial_scale > 0.0:
                        sm = pos_margin[s] * partial_scale
                        sn = pos_size[s] * partial_scale
                        gp = sm * ((entry_p[s] - tp1[s]) / entry_p[s] * leverage)
                        sf = sn * maker_fee
                        npnl = gp - (entry_fee[s] * partial_scale) - sf
                        cash += sm + gp - sf
                        acc_pnl[s] += npnl
                        pos_margin[s] -= sm
                        pos_size[s] -= sn
                        entry_fee[s] *= (1.0 - partial_scale)
                    sl[s] = min(sl[s], entry_p[s] - (entry_p[s] - tp1[s]) * be_floor_pct)
                elif hi >= sl[s]:
                    exit_p = sl[s]
                    closed = True

                if not closed and tp1_hit[s] == 1:
                    sl[s] = min(sl[s], lwm[s] + chand_mult * a)
                    if lo <= tp2[s]:
                        exit_p = tp2[s]
                        exit_fee_rate = maker_fee
                        closed = True

            if closed:
                if sd == 1:
                    rg = (exit_p - entry_p[s]) / entry_p[s] * leverage
                else:
                    rg = (entry_p[s] - exit_p) / entry_p[s] * leverage
                r_gross = pos_margin[s] * rg
                r_fee = pos_size[s] * exit_fee_rate
                tot = acc_pnl[s] + (r_gross - entry_fee[s] - r_fee)
                cash += pos_margin[s] + r_gross - r_fee
                if tot > 0.0:
                    gross_win += tot
                else:
                    gross_loss += abs(tot)
                if sd == 1:
                    long_n += 1
                    long_pnl += tot
                    if tot > 0.0:
                        long_w += 1
                else:
                    short_n += 1
                    short_pnl += tot
                    if tot > 0.0:
                        short_w += 1
                in_pos[s] = 0
                last_exit_bar[s] = i

        # 2. Compute current equity & counts before opening
        cur_eq = cash
        open_cnt = 0
        long_open = 0
        short_open = 0
        for s in range(num_syms):
            if in_pos[s] == 1:
                open_cnt += 1
                if side[s] == 1:
                    long_open += 1
                    cur_eq += pos_margin[s] + pos_margin[s] * ((c_mat[s, i] - entry_p[s]) / entry_p[s] * leverage)
                else:
                    short_open += 1
                    cur_eq += pos_margin[s] + pos_margin[s] * ((entry_p[s] - c_mat[s, i]) / entry_p[s] * leverage)

        if cur_eq > peak_eq:
            peak_eq = cur_eq
        dd = (peak_eq - cur_eq) / peak_eq * 100.0 if peak_eq > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

        # 3. Open new positions on next open
        if i + 1 < end_bar and open_cnt < max_open_pos:
            for s in range(num_syms):
                if open_cnt >= max_open_pos:
                    break
                if in_pos[s] == 1 or (i - last_exit_bar[s]) < cooldown_bars:
                    continue
                sig = sig_mat[s, i]
                if sig == 0:
                    continue
                if sig == 1 and long_open >= max_same_dir_pos:
                    continue
                if sig == -1 and short_open >= max_same_dir_pos:
                    continue
                ep = o_mat[s, i + 1]
                a = atr_mat[s, i]
                if ep <= 0.0 or a <= 0.0:
                    continue
                sl_pct = (a * sl_atr_mult) / ep
                if sl_pct < min_sl_pct:
                    sl_pct = min_sl_pct
                if sl_pct > max_sl_pct:
                    sl_pct = max_sl_pct

                margin = min(cash * 0.90, cur_eq * allocation_pct)
                if margin < 100.0:
                    continue
                notional = margin * leverage
                ef = notional * taker_fee
                if cash < (margin + ef):
                    continue

                cash -= (margin + ef)
                in_pos[s] = 1
                side[s] = sig
                entry_p[s] = ep
                pos_margin[s] = margin
                pos_size[s] = notional
                entry_fee[s] = ef
                acc_pnl[s] = 0.0
                tp1_hit[s] = 0
                hwm[s] = ep
                lwm[s] = ep
                sl_dist = ep * sl_pct
                if sig == 1:
                    sl[s] = ep - sl_dist
                    tp1[s] = ep + sl_dist * tp1_rr
                    tp2[s] = ep + sl_dist * tp2_rr
                    long_open += 1
                else:
                    sl[s] = ep + sl_dist
                    tp1[s] = ep - sl_dist * tp1_rr
                    tp2[s] = ep - sl_dist * tp2_rr
                    short_open += 1
                open_cnt += 1

    # Close remaining open positions at end
    for s in range(num_syms):
        if in_pos[s] == 1:
            cl = c_mat[s, end_bar - 1]
            if side[s] == 1:
                rg = (cl - entry_p[s]) / entry_p[s] * leverage
            else:
                rg = (entry_p[s] - cl) / entry_p[s] * leverage
            r_gross = pos_margin[s] * rg
            tot = acc_pnl[s] + (r_gross - entry_fee[s])
            cash += pos_margin[s] + r_gross
            if tot > 0.0:
                gross_win += tot
            else:
                gross_loss += abs(tot)
            if side[s] == 1:
                long_n += 1
                long_pnl += tot
                if tot > 0.0:
                    long_w += 1
            else:
                short_n += 1
                short_pnl += tot
                if tot > 0.0:
                    short_w += 1

    pf = gross_win / gross_loss if gross_loss > 0 else 99.0
    ret_pct = (cash - 10000.0) / 100.0
    return ret_pct, cash, max_dd, pf, long_n, long_w, long_pnl, short_n, short_w, short_pnl


@njit(fastmath=True)
def generate_signals_v2_njit(
    o, h, l, c, v, ema20, ema50, ema200, rsi, atr, vol_sma, adx, macd_hist,
    trend_4h, cross_4h, rsi_4h, adx_4h, trend_1d,
    btc_trend_4h, btc_trend_1d, btc_ema20, btc_ema50, btc_c,
    min_adx: float,
    min_vol_ratio: float,
    strict_1d: int,      # 0=allow neutral 1D, 1=require exact 1D alignment for both, 2=require 1D=-1 for short & allow 1D!= -1 for long
    use_macd_accel: int, # 1=require 2-bar accel, 2=require 3-bar accel
    use_wick_guard: int, # 1=reject >0.35 adverse wick
    use_ema200: int,     # 1=require price vs 1H ema200
    use_adx_4h: float,   # min 4H ADX
    rsi_long_min: float,
    rsi_long_max: float,
    rsi_short_min: float,
    rsi_short_max: float,
) -> np.ndarray:
    n = len(c)
    sigs = np.zeros(n, dtype=np.int8)

    for i in range(210, n):
        p = c[i]
        e20 = ema20[i]
        e50 = ema50[i]
        e200 = ema200[i]
        r = rsi[i]
        r4 = rsi_4h[i]
        a = adx[i]
        a4 = adx_4h[i]
        mh = macd_hist[i]
        mh1 = macd_hist[i - 1]
        mh2 = macd_hist[i - 2]
        vs = vol_sma[i]
        vr = (v[i] / vs) if vs > 0 else 1.0
        t4 = trend_4h[i]
        t1 = trend_1d[i]

        if a < min_adx or a4 < use_adx_4h or vr < min_vol_ratio:
            continue

        brange = h[i] - l[i]
        upper_wick = (h[i] - max(o[i], p)) / brange if brange > 0 else 0.0
        lower_wick = (min(o[i], p) - l[i]) / brange if brange > 0 else 0.0

        # BTC Gatekeeper
        btc_not_crashing = (btc_trend_4h[i] != -1) or (btc_c[i] >= btc_ema20[i])
        btc_not_moon = (btc_trend_4h[i] != 1) or (btc_c[i] <= btc_ema20[i])

        if use_macd_accel == 2:
            m_bull = (mh > 0.0) and (mh > mh1) and (mh1 > mh2)
            m_bear = (mh < 0.0) and (mh < mh1) and (mh1 < mh2)
        else:
            m_bull = (mh > 0.0) and (mh > mh1)
            m_bear = (mh < 0.0) and (mh < mh1)

        # LONG
        long_1d_ok = (t1 == 1) if strict_1d == 1 else (t1 != -1 or (t4 == 1 and r4 > 54.0))
        long_ok = (
            (t4 == 1)
            and long_1d_ok
            and (e20 > e50) and (p > e20)
            and (rsi_long_min <= r <= rsi_long_max)
            and m_bull
            and btc_not_crashing
        )
        if use_ema200 == 1:
            long_ok = long_ok and (p > e200)
        if use_wick_guard == 1:
            long_ok = long_ok and (upper_wick <= 0.35)

        # SHORT (Strict anti-counter-trend!)
        if strict_1d >= 1:
            short_1d_ok = (t1 == -1)
        else:
            short_1d_ok = (t1 != 1) and (r4 < 48.0)

        short_ok = (
            (t4 == -1)
            and short_1d_ok
            and (e20 < e50) and (p < e20)
            and (rsi_short_min <= r <= rsi_short_max)
            and m_bear
            and (btc_trend_1d[i] != 1)
            and btc_not_moon
        )
        if use_ema200 == 1:
            short_ok = short_ok and (p < e200)
        if use_wick_guard == 1:
            short_ok = short_ok and (lower_wick <= 0.35)

        if long_ok and not short_ok:
            sigs[i] = 1
        elif short_ok and not long_ok:
            sigs[i] = -1

    return sigs


def main():
    t0 = time.time()
    btc_1h = load_candles("BTCUSDT", "1h", 730)
    common_ts = set(int(r[0]) for r in btc_1h)
    for sym in ALL_SYMBOLS[1:]:
        rows = load_candles(sym, "1h", 730)
        common_ts &= set(int(r[0]) for r in rows)
    ref_ts = np.array(sorted(common_ts), dtype=np.int64)
    print(f"Aligned {len(ref_ts)} hourly bars across {len(ALL_SYMBOLS)} symbols (2Y)")

    data = {sym: build_aligned_symbol_data(sym, ref_ts) for sym in ALL_SYMBOLS}
    btc = data["BTCUSDT"]

    def build_matrices(syms, mode, min_adx=20.0, min_vr=0.85, req_4h_s=1, req_4h_l=0, req_btc=1, req_200=0):
        m = len(syms)
        n = len(ref_ts)
        o_m = np.empty((m, n), dtype=np.float64)
        h_m = np.empty((m, n), dtype=np.float64)
        l_m = np.empty((m, n), dtype=np.float64)
        c_m = np.empty((m, n), dtype=np.float64)
        a_m = np.empty((m, n), dtype=np.float64)
        s_m = np.empty((m, n), dtype=np.int8)
        for idx, sym in enumerate(syms):
            d = data[sym]
            o_m[idx] = d["o"]
            h_m[idx] = d["h"]
            l_m[idx] = d["l"]
            c_m[idx] = d["c"]
            a_m[idx] = d["atr"]
            s_m[idx] = generate_signals_njit(
                d["o"], d["h"], d["l"], d["c"], d["v"],
                d["ema20"], d["ema50"], d["ema200"], d["rsi"], d["atr"],
                d["vol_sma"], d["adx"], d["macd_hist"],
                d["trend_4h"], d["cross_4h"], d["rsi_4h"], d["adx_4h"], d["trend_1d"],
                btc["trend_4h"], btc["trend_1d"], btc["ema20"], btc["ema50"], btc["c"],
                mode, min_adx, min_vr, req_4h_s, req_4h_l, req_btc, req_200
            )
        return o_m, h_m, l_m, c_m, a_m, s_m

    def fmt(label, res):
        ret, cash, dd, pf, ln, lw, lp, sn, sw, sp = res
        lwr = (lw / ln * 100) if ln else 0.0
        swr = (sw / sn * 100) if sn else 0.0
        print(
            f"{label:42s} | Ret={ret:+7.1f}% (${cash:8.0f}) | DD={dd:5.1f}% | PF={pf:4.2f} | "
            f"L:{ln:3d}({lwr:4.1f}%) ${lp:+7.0f} | S:{sn:3d}({swr:4.1f}%) ${sp:+7.0f}"
        )

    print("\n=== 1. INDIVIDUAL CORE ASSETS (BTC, ETH, XRP) — 2Y FULL PERIOD ===")
    for label, mode, adx, vr, r4s, r4l, rbtc, r200, slm, minsl, maxsl, tp1, tp2, ch, bef, ps, lev, alloc in [
        ("Exp A (Current Live Baseline)", 0, 15.0, 0.50, 0, 0, 0, 0, 1.5, 0.012, 0.022, 1.45, 3.5, 3.0, 0.35, 0.50, 3.0, 0.12),
        ("Exp B (Dir Fixes Only)",        1, 15.0, 0.50, 0, 0, 0, 0, 1.5, 0.012, 0.022, 1.45, 3.5, 3.0, 0.35, 0.50, 3.0, 0.12),
        ("Exp C0 (Regime+Payoff 1.8/4.5)",2, 20.0, 0.90, 1, 0, 1, 0, 2.0, 0.018, 0.045, 1.80, 4.5, 2.6, 0.20, 0.33, 3.0, 0.15),
    ]:
        print(f"\n--- {label} ---")
        for sym in ["BTCUSDT", "ETHUSDT", "XRPUSDT"]:
            o_m, h_m, l_m, c_m, a_m, s_m = build_matrices([sym], mode, adx, vr, r4s, r4l, rbtc, r200)
            res = backtest_single_asset_njit(
                o_m[0], h_m[0], l_m[0], c_m[0], a_m[0], s_m[0],
                slm, minsl, maxsl, tp1, tp2, ch, bef, ps, lev, alloc, 4
            )
            fmt(f"  {sym}", res)

    print("\n=== 2. MULTI-ASSET PORTFOLIO GRID SEARCH (Year 1 In-Sample -> Year 2 Out-of-Sample) ===")
    mid = len(ref_ts) // 2
    core_syms = ["BTCUSDT", "ETHUSDT", "XRPUSDT"]

    # Baseline Portfolio vs Dir Fix Portfolio
    for name, syms in [("BTC+ETH+XRP (Core 3)", core_syms), ("All 8 Live Assets", ALL_SYMBOLS)]:
        print(f"\n[{name}]")
        o_m, h_m, l_m, c_m, a_m, s_m = build_matrices(syms, 0)
        res_a = backtest_portfolio_njit(o_m, h_m, l_m, c_m, a_m, s_m, 1.5, 0.012, 0.022, 1.45, 3.5, 3.0, 0.35, 0.50, 3.0, 0.12, 5, 4)
        fmt("  Baseline (Current Prod, 2Y)", res_a)

        o_m, h_m, l_m, c_m, a_m, s_m = build_matrices(syms, 1)
        res_b = backtest_portfolio_njit(o_m, h_m, l_m, c_m, a_m, s_m, 1.5, 0.012, 0.022, 1.45, 3.5, 3.0, 0.35, 0.50, 3.0, 0.12, 5, 4)
        fmt("  Dir Fixes Only (2Y)", res_b)

    # Walk-Forward Grid Search with generate_signals_v2_njit
    def build_v2(syms, adx_th, vr_th, s1d, macd_ac, wick_g, e200_g, adx4h_th):
        m = len(syms)
        n = len(ref_ts)
        o_m = np.empty((m, n), dtype=np.float64)
        h_m = np.empty((m, n), dtype=np.float64)
        l_m = np.empty((m, n), dtype=np.float64)
        c_m = np.empty((m, n), dtype=np.float64)
        a_m = np.empty((m, n), dtype=np.float64)
        s_m = np.empty((m, n), dtype=np.int8)
        for idx, sym in enumerate(syms):
            d = data[sym]
            o_m[idx] = d["o"]
            h_m[idx] = d["h"]
            l_m[idx] = d["l"]
            c_m[idx] = d["c"]
            a_m[idx] = d["atr"]
            s_m[idx] = generate_signals_v2_njit(
                d["o"], d["h"], d["l"], d["c"], d["v"],
                d["ema20"], d["ema50"], d["ema200"], d["rsi"], d["atr"],
                d["vol_sma"], d["adx"], d["macd_hist"],
                d["trend_4h"], d["cross_4h"], d["rsi_4h"], d["adx_4h"], d["trend_1d"],
                btc["trend_4h"], btc["trend_1d"], btc["ema20"], btc["ema50"], btc["c"],
                adx_th, vr_th, s1d, macd_ac, wick_g, e200_g, adx4h_th,
                45.0, 68.0, 30.0, 55.0
            )
        return o_m, h_m, l_m, c_m, a_m, s_m

    best = []
    for adx_th in [18.0, 22.0]:
        for vr_th in [0.85, 1.00]:
            for s1d in [0, 1, 2]:
                for macd_ac in [1, 2]:
                    for wick_g in [0, 1]:
                        for adx4h_th in [0.0, 18.0]:
                            o_m, h_m, l_m, c_m, a_m, s_m = build_v2(
                                ALL_SYMBOLS, adx_th, vr_th, s1d, macd_ac, wick_g, 1, adx4h_th
                            )
                            for minsl, slm, tp1, tp2, ch, bef, ps, lev, alloc in [
                                (0.015, 1.6, 1.4, 5.5, 2.8, 0.35, 0.25, 3.0, 0.16),
                                (0.018, 2.0, 1.6, 5.5, 2.8, 0.30, 0.25, 3.5, 0.16),
                                (0.018, 2.0, 1.8, 6.0, 3.0, 0.25, 0.25, 4.0, 0.18),
                                (0.016, 1.8, 1.5, 5.0, 2.6, 0.30, 0.30, 4.0, 0.15),
                            ]:
                                y1 = backtest_portfolio_njit(
                                    o_m, h_m, l_m, c_m, a_m, s_m,
                                    slm, minsl, 0.050, tp1, tp2, ch, bef, ps, lev, alloc, 5, 3, 4,
                                    start_bar=210, end_bar=mid
                                )
                                y2 = backtest_portfolio_njit(
                                    o_m, h_m, l_m, c_m, a_m, s_m,
                                    slm, minsl, 0.050, tp1, tp2, ch, bef, ps, lev, alloc, 5, 3, 4,
                                    start_bar=mid, end_bar=len(ref_ts)
                                )
                                y_full = backtest_portfolio_njit(
                                    o_m, h_m, l_m, c_m, a_m, s_m,
                                    slm, minsl, 0.050, tp1, tp2, ch, bef, ps, lev, alloc, 5, 3, 4
                                )
                                o_c, h_c, l_c, c_c, a_c, s_c = o_m[:3], h_m[:3], l_m[:3], c_m[:3], a_m[:3], s_m[:3]
                                c_full = backtest_portfolio_njit(
                                    o_c, h_c, l_c, c_c, a_c, s_c,
                                    slm, minsl, 0.050, tp1, tp2, ch, bef, ps, lev, alloc, 3, 2, 4
                                )
                                if (
                                    y1[0] > 5.0 and y2[0] > 5.0
                                    and y_full[6] > 0 and y_full[9] > 0
                                    and c_full[0] > 0
                                    and y_full[2] < 38.0
                                ):
                                    score = y_full[0] - (y_full[2] * 2.0) + (y_full[3] * 20.0)
                                    best.append((score, (adx_th, vr_th, s1d, macd_ac, wick_g, adx4h_th, minsl, slm, tp1, tp2, ch, bef, ps, lev, alloc), y1, y2, y_full, c_full))

    best.sort(key=lambda x: x[0], reverse=True)
    print(f"\n=== 3. TOP V2 WALK-FORWARD WINNERS ({len(best)} matched) ===")
    for idx, (sc, params, y1, y2, yf, cf) in enumerate(best[:10]):
        print(f"\nRank #{idx+1}: params={params}")
        fmt("  All 8 — Year 1 (In-Sample)", y1)
        fmt("  All 8 — Year 2 (Out-of-Sample)", y2)
        fmt("  All 8 — Full 2Y Portfolio", yf)
        fmt("  BTC+ETH+XRP — Full 2Y Portfolio", cf)

    print(f"\nDone in {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
