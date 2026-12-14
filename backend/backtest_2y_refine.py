"""
Refined 2Y Numba Walk-Forward Research:
Tests Risk-Normalized Sizing, Pullback + Momentum Entries, Volatility Regimes,
and Early Trailing/TP1/TP2 Geometry across Core 3 (BTC/ETH/XRP) & All 8 symbols.
"""

import os
import sys
import time
import numpy as np
from numba import njit

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.backtest_2y_profitability import (
    ALL_SYMBOLS,
    build_aligned_symbol_data,
    load_candles,
)


@njit(fastmath=True)
def gen_signals_v3_njit(
    o, h, l, c, v, ema20, ema50, ema200, rsi, atr, vol_sma, adx, macd_hist,
    trend_4h, cross_4h, rsi_4h, adx_4h, trend_1d,
    btc_trend_4h, btc_trend_1d, btc_ema20, btc_ema50, btc_c,
    entry_style: int,   # 0=MACD 3-bar accel, 1=MACD 2-bar + pullback-near-EMA20 allowed, 2=Pullback-bounce OR Breakout
    min_adx: float,
    min_vr: float,
    use_btc_align: int,
    max_dist_ema20: float, # avoid chasing overextended candles > X% away from EMA20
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

        if a < min_adx or vr < min_vr or a4 < 16.0:
            continue

        brange = h[i] - l[i]
        upper_wick = (h[i] - max(o[i], p)) / brange if brange > 0 else 0.0
        lower_wick = (min(o[i], p) - l[i]) / brange if brange > 0 else 0.0
        dist_e20 = abs(p - e20) / e20 if e20 > 0 else 0.0
        if dist_e20 > max_dist_ema20:
            continue

        # Anti-counter-trend BTC gatekeeper
        btc_l_ok = (btc_trend_4h[i] != -1) or (btc_c[i] >= btc_ema20[i])
        btc_s_ok = (btc_trend_1d[i] != 1) and ((btc_trend_4h[i] != 1) or (btc_c[i] <= btc_ema20[i]))
        if use_btc_align == 2:
            btc_l_ok = btc_trend_4h[i] == 1 or (btc_ema20[i] > btc_ema50[i] and btc_c[i] > btc_ema20[i])
            btc_s_ok = (btc_trend_1d[i] == -1) and (btc_trend_4h[i] == -1)

        if entry_style == 0:
            m_bull = (mh > 0.0) and (mh > mh1) and (mh1 > mh2)
            m_bear = (mh < 0.0) and (mh < mh1) and (mh1 < mh2)
        elif entry_style == 1:
            pull_bull = (l[i] <= e20 * 1.004) and (p > e20) and (p > o[i]) and (mh > mh1)
            pull_bear = (h[i] >= e20 * 0.996) and (p < e20) and (p < o[i]) and (mh < mh1)
            m_bull = ((mh > 0.0) and (mh > mh1) and (mh1 > mh2)) or pull_bull
            m_bear = ((mh < 0.0) and (mh < mh1) and (mh1 < mh2)) or pull_bear
        else:
            high12 = np.max(h[i - 12 : i])
            low12 = np.min(l[i - 12 : i])
            brk_bull = (p > high12) and (vr >= 1.15) and (mh > 0.0)
            brk_bear = (p < low12) and (vr >= 1.15) and (mh < 0.0)
            m_bull = ((mh > 0.0) and (mh > mh1) and (mh1 > mh2)) or brk_bull
            m_bear = ((mh < 0.0) and (mh < mh1) and (mh1 < mh2)) or brk_bear

        # LONG: macro not bearish, 4H bullish, 1H structure aligned, no top-wick trap
        long_ok = (
            (t4 == 1)
            and (t1 != -1 or (t4 == 1 and r4 > 54.0))
            and (p > e200) and (e20 > e50) and (p > e20)
            and (45.0 <= r <= 69.0)
            and (upper_wick <= 0.35)
            and m_bull
            and btc_l_ok
        )

        # SHORT: macro 1D strictly BEARISH, 4H strictly BEARISH, 1H structure below EMA200 & EMA50, no bottom-wick squeeze
        short_ok = (
            (t4 == -1)
            and (t1 == -1)
            and (p < e200) and (e20 < e50) and (p < e20)
            and (30.0 <= r <= 54.0)
            and (lower_wick <= 0.35)
            and m_bear
            and btc_s_ok
        )

        if long_ok and not short_ok:
            sigs[i] = 1
        elif short_ok and not long_ok:
            sigs[i] = -1

    return sigs


@njit(fastmath=True)
def backtest_portfolio_risk_njit(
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
    risk_per_trade_pct: float,  # e.g. 0.02 = risk 2% equity if SL hits (with fees)
    max_alloc_pct: float,       # cap margin at e.g. 0.25 equity
    max_open_pos: int,
    max_same_dir_pos: int,
    cooldown_bars: int = 4,
    taker_fee: float = 0.0005,
    maker_fee: float = 0.0002,
    start_bar: int = 210,
    end_bar: int = -1,
):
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

                # Volatility-normalized position sizing: risk exact equity fraction per stop-out
                risk_usd = cur_eq * risk_per_trade_pct
                target_notional = risk_usd / (sl_pct + taker_fee * 2.0)
                margin = target_notional / leverage
                max_margin = cur_eq * max_alloc_pct
                if margin > max_margin:
                    margin = max_margin
                if margin > cash * 0.90:
                    margin = cash * 0.90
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


def main():
    t0 = time.time()
    btc_1h = load_candles("BTCUSDT", "1h", 730)
    common_ts = set(int(r[0]) for r in btc_1h)
    for sym in ALL_SYMBOLS[1:]:
        rows = load_candles(sym, "1h", 730)
        common_ts &= set(int(r[0]) for r in rows)
    ref_ts = np.array(sorted(common_ts), dtype=np.int64)
    mid = len(ref_ts) // 2
    data = {sym: build_aligned_symbol_data(sym, ref_ts) for sym in ALL_SYMBOLS}
    btc = data["BTCUSDT"]

    def build_v3(syms, style, min_adx, min_vr, btc_al, max_dist):
        m, n = len(syms), len(ref_ts)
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
            s_m[idx] = gen_signals_v3_njit(
                d["o"], d["h"], d["l"], d["c"], d["v"],
                d["ema20"], d["ema50"], d["ema200"], d["rsi"], d["atr"],
                d["vol_sma"], d["adx"], d["macd_hist"],
                d["trend_4h"], d["cross_4h"], d["rsi_4h"], d["adx_4h"], d["trend_1d"],
                btc["trend_4h"], btc["trend_1d"], btc["ema20"], btc["ema50"], btc["c"],
                style, min_adx, min_vr, btc_al, max_dist
            )
        return o_m, h_m, l_m, c_m, a_m, s_m

    def fmt(label, res):
        ret, cash, dd, pf, ln, lw, lp, sn, sw, sp = res
        lwr = (lw / ln * 100) if ln else 0.0
        swr = (sw / sn * 100) if sn else 0.0
        print(
            f"{label:40s} | Ret={ret:+7.1f}% (${cash:8.0f}) | DD={dd:5.1f}% | PF={pf:4.2f} | "
            f"L:{ln:3d}({lwr:4.1f}%) ${lp:+7.0f} | S:{sn:3d}({swr:4.1f}%) ${sp:+7.0f}"
        )

    best = []
    for style in [0, 1, 2]:
        for min_adx in [18.0, 21.0]:
            for min_vr in [0.95, 1.15]:
                for btc_al in [1, 2]:
                    for max_dist in [0.030, 0.055]:
                        o_m, h_m, l_m, c_m, a_m, s_m = build_v3(
                            ALL_SYMBOLS, style, min_adx, min_vr, btc_al, max_dist
                        )
                        for slm, minsl, tp1, tp2, ch, bef, ps, lev, rpt, mxa in [
                            (1.8, 0.016, 1.5, 5.5, 2.8, 0.25, 0.25, 4.0, 0.015, 0.20),
                            (2.0, 0.018, 1.8, 6.0, 3.0, 0.25, 0.25, 4.0, 0.018, 0.22),
                            (2.0, 0.018, 2.0, 6.5, 3.0, 0.30, 0.20, 4.0, 0.020, 0.24),
                            (2.2, 0.020, 1.8, 5.5, 2.8, 0.25, 0.30, 3.5, 0.018, 0.20),
                        ]:
                            y1 = backtest_portfolio_risk_njit(
                                o_m, h_m, l_m, c_m, a_m, s_m,
                                slm, minsl, 0.045, tp1, tp2, ch, bef, ps, lev, rpt, mxa, 5, 3, 4, 0.0005, 0.0002,
                                start_bar=210, end_bar=mid
                            )
                            y2 = backtest_portfolio_risk_njit(
                                o_m, h_m, l_m, c_m, a_m, s_m,
                                slm, minsl, 0.045, tp1, tp2, ch, bef, ps, lev, rpt, mxa, 5, 3, 4, 0.0005, 0.0002,
                                start_bar=mid, end_bar=len(ref_ts)
                            )
                            yf = backtest_portfolio_risk_njit(
                                o_m, h_m, l_m, c_m, a_m, s_m,
                                slm, minsl, 0.045, tp1, tp2, ch, bef, ps, lev, rpt, mxa, 5, 3, 4
                            )
                            cf = backtest_portfolio_risk_njit(
                                o_m[:3], h_m[:3], l_m[:3], c_m[:3], a_m[:3], s_m[:3],
                                slm, minsl, 0.045, tp1, tp2, ch, bef, ps, lev, rpt, mxa, 3, 2, 4
                            )
                            if (
                                y1[0] > 15.0 and y2[0] > 15.0
                                and yf[6] > 0 and yf[9] > 0
                                and cf[0] > 15.0 and cf[6] > 0 and cf[9] > 0
                                and yf[2] < 32.0 and cf[2] < 28.0
                            ):
                                score = yf[0] + cf[0] - (yf[2] * 2.5) + (yf[3] * 40.0)
                                best.append((score, (style, min_adx, min_vr, btc_al, max_dist, slm, minsl, tp1, tp2, ch, bef, ps, lev, rpt, mxa), y1, y2, yf, cf))

    best.sort(key=lambda x: x[0], reverse=True)
    print(f"=== TOP RISK-NORMALIZED WALK-FORWARD WINNERS ({len(best)} matched) ===")
    for idx, (sc, params, y1, y2, yf, cf) in enumerate(best[:10]):
        print(f"\nRank #{idx+1}: params={params}")
        fmt("  All 8 — Year 1", y1)
        fmt("  All 8 — Year 2", y2)
        fmt("  All 8 — Full 2Y", yf)
        fmt("  BTC+ETH+XRP — Full 2Y", cf)

    print(f"\nDone in {time.time() - t0:.2f}s")


if __name__ == "__main__":
    main()
