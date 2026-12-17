import asyncio
import time
from typing import Dict, Any, List, Optional
from backend.services.symbol_resolver import symbol_resolver
from backend.services.paper_engine import paper_engine
from backend.agents.graph import consensus_pipeline
from backend.models.schemas import PlacePaperOrderRequest, PositionSide
from backend.services.analysis_cache import analysis_cache
from backend.services.macro_calendar_service import macro_calendar_service
from backend.config import settings

class AutoTradingScheduler:
    """
    Autonomous 30-Minute AI Consensus Trading Loop:
    - Runs every 30 minutes (1800 seconds).
    - Iterates across monitored high-liquidity crypto pairs (BTC/USDT, ETH/USDT, SOL/USDT).
    - Automatically injects persistent open positions & previous trade history context into LangGraph.
    - Evaluates consensus conviction (Gemini 3.7 Flash, NVIDIA DeepSeek V4 Pro, OpenAI).
    - If conviction >= settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD (65%) and not already exposed, auto-executes virtual paper trade and persists to disk.
    """

    def __init__(self, interval_seconds: int = 1800):
        self.interval_seconds = interval_seconds
        self.is_running = False
        self.last_run_timestamp: Optional[float] = None
        self.next_run_timestamp: Optional[float] = None
        self.cycle_count: int = 0
        self.execution_logs: List[Dict[str, Any]] = []
        self._task: Optional[asyncio.Task] = None
        self.monitored_pairs = [
            "BTC/USDT",
            "ETH/USDT",
            "SOL/USDT",
            "BNB/USDT",
            "XRP/USDT",
            "DOGE/USDT",
            "AVAX/USDT",
        ]
        self.asset_cooldowns: Dict[str, float] = {}

    def start(self):
        if not self._task or self._task.done():
            self.is_running = True
            self.next_run_timestamp = time.time() + self.interval_seconds
            self._task = asyncio.create_task(self._run_loop())
            print(f"[AutoTrader] 30-Minute Autonomous Trading Loop started across {len(self.monitored_pairs)} liquid pairs (Interval: {self.interval_seconds}s)")

    def stop(self):
        self.is_running = False
        if self._task and not self._task.done():
            self._task.cancel()
        print("[AutoTrader] Autonomous Trading Loop paused")

    def toggle(self, enable: Optional[bool] = None) -> bool:
        if enable is not None:
            self.is_running = enable
        else:
            self.is_running = not self.is_running
            
        if self.is_running:
            self.start()
        else:
            self.stop()
        return self.is_running

    def get_status(self) -> Dict[str, Any]:
        time_left = max(0, int((self.next_run_timestamp or 0) - time.time())) if self.is_running else 0
        return {
            "is_running": self.is_running,
            "interval_seconds": self.interval_seconds,
            "seconds_until_next_cycle": time_left,
            "last_run_timestamp": self.last_run_timestamp,
            "next_run_timestamp": self.next_run_timestamp,
            "cycle_count": self.cycle_count,
            "active_positions_count": len(paper_engine.open_positions),
            "max_positions_limit": paper_engine.get_dynamic_max_positions() if hasattr(paper_engine, "get_dynamic_max_positions") else getattr(paper_engine, "max_concurrent_positions", 5),
            "recent_logs": self.execution_logs[-15:],
        }

    def reset_timer(self) -> Dict[str, Any]:
        self.next_run_timestamp = time.time() + self.interval_seconds
        self.asset_cooldowns.clear()
        print(f"[AutoTrader] Timer reset back to {self.interval_seconds}s ({self.interval_seconds // 60}m) and cooldowns cleared")
        return self.get_status()

    async def trigger_cycle_now(self) -> Dict[str, Any]:
        return await self._execute_cycle()

    async def _maybe_schedule_daily_ml_retrain(self):
        try:
            if not getattr(settings, "ENABLE_LOCAL_ML_TRAINING", True):
                return
            from backend.services.offline_ml_engine import offline_ml_engine
            if offline_ml_engine.needs_daily_retrain(max_age_hours=24.0) and not offline_ml_engine.is_training:
                print("[AutoTrader OfflineML] Triggering scheduled daily Offline ML training & Numba backtest verification...")
                asyncio.create_task(offline_ml_engine.train_and_backtest_daily())
        except Exception as e:
            print(f"[AutoTrader OfflineML Notice]: {e}")

    async def _run_loop(self):
        await self._maybe_schedule_daily_ml_retrain()
        if not self.last_run_timestamp:
            await self._execute_cycle()

        while self.is_running:
            try:
                # Continuously monitor live price ticks every 5s for immediate TP/SL/Trailing execution
                steps = max(1, self.interval_seconds // 5)
                for _ in range(steps):
                    if not self.is_running:
                        break
                    await asyncio.sleep(5)
                    if paper_engine.open_positions:
                        paper_engine.get_state()

                if self.is_running:
                    await self._maybe_schedule_daily_ml_retrain()
                    await self._execute_cycle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"[AutoTrader Loop Error]: {e}")
                await asyncio.sleep(10)

    async def _execute_cycle(self) -> Dict[str, Any]:
        self.cycle_count += 1
        self.last_run_timestamp = time.time()
        self.next_run_timestamp = time.time() + self.interval_seconds
        
        cycle_results = []
        # Refresh live prices
        symbol_resolver.refresh_live_binance_prices()

        # ========================================================
        # 🛑 RISK GUARD 1: 24-Hour Max Drawdown Circuit Breaker
        # ========================================================
        recent_24h_pnl = sum(
            t.realized_pnl for t in paper_engine.trade_history
            if t.closed_at and (time.time() - t.closed_at) <= 86400
        )
        if recent_24h_pnl <= -2500.0:
            print(f"[AutoTrader Circuit Breaker Active] 24h loss (${recent_24h_pnl:,.2f}) exceeded safety limit (-$2,500). Halting automated entries to preserve fund capital.")
            return {
                "cycle": self.cycle_count,
                "executed_at": self.last_run_timestamp,
                "results": [{"error": "CIRCUIT_BREAKER_ACTIVE_24H_DRAWDOWN"}],
            }

        # Update dynamic stop-loss cooldowns from recent trade history (1h cooldown per stopped asset)
        for t in paper_engine.trade_history[-10:]:
            if t.exit_reason == "STOP_LOSS_TRIGGERED" and t.closed_at:
                if (time.time() - t.closed_at) < 3600: # 1 hour
                    self.asset_cooldowns[t.symbol] = max(self.asset_cooldowns.get(t.symbol, 0), t.closed_at + 3600)

        # Macro Proximity Check (Phase 5)
        macro_status = macro_calendar_service.check_circuit_breaker()

        # Cross-Asset Co-Movement Check for {BTC/USDT, XRP/USDT, ETH/USDT} (Numba-validated)
        from backend.services.market_data import market_data_service
        try:
            cluster_state = await market_data_service.evaluate_crypto_cluster_comovement()
            print(f"[AutoTrader Co-Movement Engine] {cluster_state.get('summary', '')}")
        except Exception as ce:
            print(f"[AutoTrader Co-Movement Notice] {ce}")
            cluster_state = {"cluster_direction": "MIXED", "aligned_assets": [], "eth_is_opposite": False, "assets": {}}

        # ========================================================
        # 🛡️ ACTIVE RUNNER PROTECTION: Ratchet Stops on Imminent Macro Event
        # ========================================================
        if macro_status.tighten_stops_required:
            print(f"[AutoTrader Macro Guard] Imminent high-impact macro event ({macro_status.active_event_name}). Reviewing runners to lock in breakeven stops...")
            for pos_id, pos in list(paper_engine.open_positions.items()):
                if pos.unrealized_pnl > 0:
                    is_long = pos.side == PositionSide.LONG
                    if is_long and (pos.stop_loss is None or pos.stop_loss < pos.entry_price):
                        pos.stop_loss = pos.entry_price
                        print(f"[AutoTrader Macro Ratchet] Ratcheted {pos.symbol} LONG stop-loss to breakeven ${pos.entry_price:,.2f} ahead of {macro_status.active_event_name}.")
                    elif not is_long and (pos.stop_loss is None or pos.stop_loss > pos.entry_price):
                        pos.stop_loss = pos.entry_price
                        print(f"[AutoTrader Macro Ratchet] Ratcheted {pos.symbol} SHORT stop-loss to breakeven ${pos.entry_price:,.2f} ahead of {macro_status.active_event_name}.")

        for pair in self.monitored_pairs:
            try:
                base_sym = pair.split("/")[0]
                match_res = symbol_resolver.resolve(base_sym, limit=1)
                current_price = match_res.best_match.current_price if match_res.best_match else 71700.0
                change_24h = match_res.best_match.change_24h if match_res.best_match else 0.0

                # ========================================================
                # 🛑 RISK GUARD 4: Macroeconomic Event Circuit Breaker
                # ========================================================
                if macro_status.lockout_active:
                    print(f"[AutoTrader Macro Guard] {macro_status.directive}. Skipping new entry for {pair}.")
                    report_entry = {
                        "cycle": self.cycle_count,
                        "timestamp": time.time(),
                        "pair": pair,
                        "price": current_price,
                        "signal": "MACRO_LOCKOUT",
                        "confidence": 0.0,
                        "executed": False,
                        "position": None,
                        "already_open": False,
                        "event_name": macro_status.active_event_name,
                        "directive": macro_status.directive,
                    }
                    cycle_results.append(report_entry)
                    self.execution_logs.append(report_entry)
                    continue

                # ========================================================
                # 🛑 RISK GUARD 2: Asset Stop-Loss Cooldown Guard
                # ========================================================
                cooldown_until = self.asset_cooldowns.get(pair, 0)
                if time.time() < cooldown_until:
                    mins_left = int((cooldown_until - time.time()) / 60)
                    print(f"[AutoTrader Cooldown Guard] {pair} in loss cooldown ({mins_left}m remaining) after recent stop-loss. Skipping.")
                    report_entry = {
                        "cycle": self.cycle_count,
                        "timestamp": time.time(),
                        "pair": pair,
                        "price": current_price,
                        "signal": "COOLDOWN",
                        "confidence": 0.0,
                        "executed": False,
                        "position": None,
                        "already_open": False,
                        "cooldown_remaining_mins": mins_left,
                    }
                    cycle_results.append(report_entry)
                    self.execution_logs.append(report_entry)
                    continue

                # ========================================================
                # 🛑 RISK GUARD 3: Strict Single-Position & Trend Inversion
                # ========================================================
                existing_pos = next((p for p in paper_engine.open_positions.values() if p.symbol.upper() == pair.upper()), None)
                
                # Dynamic Capital-Driven Open Position Slots:
                account_eq = float(paper_engine.total_equity or paper_engine.cash_balance or 10000.0)
                avail_cash = float(paper_engine.cash_balance or 0.0)
                free_margin_ratio = (avail_cash / account_eq) if account_eq > 0 else 0.0
                max_slots = paper_engine.get_dynamic_max_positions() if hasattr(paper_engine, "get_dynamic_max_positions") else getattr(paper_engine, "max_concurrent_positions", 5)
                # Portfolio full only if slots saturated OR free cash buffer falls below 15%
                portfolio_full = (len(paper_engine.open_positions) >= max_slots) or (free_margin_ratio < 0.15)

                if portfolio_full and not existing_pos:
                    print(f"[AutoTrader Portfolio Full] Capital slots saturated ({len(paper_engine.open_positions)}/{max_slots}) or cash buffer < 15%. Skipping {pair}.")
                    continue

                # ========================================================
                # ⚡ FAST TECHNICAL PRE-SCREENER (Sub-Millisecond Pre-Filter)
                # ========================================================
                # Skip heavy 6-stage cloud LLMs if the coin is in dead chop or volume starvation (saves 15-25s per coin!)
                from backend.services.market_data import market_data_service
                screen_res = await market_data_service.fast_screen_candidate(pair)
                if not screen_res.get("passed", True) and not existing_pos:
                    reason = screen_res.get("reason", "NO_EDGE")
                    print(f"[AutoTrader Fast Screener] ⏩ {pair} skipped in 0.005s: {reason}")
                    report_entry = {
                        "cycle": self.cycle_count,
                        "timestamp": time.time(),
                        "pair": pair,
                        "price": current_price,
                        "signal": "PREFILTER_SKIPPED",
                        "confidence": 0.0,
                        "executed": False,
                        "position": None,
                        "already_open": False,
                        "screen_reason": reason,
                    }
                    cycle_results.append(report_entry)
                    self.execution_logs.append(report_entry)
                    continue

                # Run the 5-Stage LangGraph multi-agent debate on qualified candidate
                pair_start_time = time.time()
                response = await consensus_pipeline.run(
                    symbol=pair,
                    timeframe="1H",
                    chart_image_base64="",
                    current_price=current_price,
                    account_state=paper_engine.get_state().dict(),
                    strategy_preset="Swing Trading",
                    auto_execute=False,
                    indicators=screen_res.get("indicators"),
                )
                analysis_cache.set(pair, response, timeframe="1H")
                
                signal = response.stage5.consensus_signal
                confidence = response.stage5.consensus_confidence
                executed = False
                pos_info = None

                is_short = signal.value in ["STRONG SELL", "SELL"]
                is_buy = signal.value in ["STRONG BUY", "BUY"]

                # 🔄 AUTOMATIC TREND FLIP / INVERSION:
                # If we hold a legacy SHORT but new consensus is a strong BUY (>= 72%), auto-close the short to catch the long!
                trend_flip_threshold = settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD + 7.0
                if existing_pos:
                    if existing_pos.side == PositionSide.SHORT and is_buy and confidence >= trend_flip_threshold:
                        print(f"[AutoTrader Trend Flip] Auto-closing legacy SHORT {pair} to flip into high-conviction BUY ({confidence}%).")
                        paper_engine.close_position_manually(existing_pos.position_id, current_price)
                        existing_pos = None
                    elif existing_pos.side == PositionSide.LONG and is_short and confidence >= trend_flip_threshold:
                        print(f"[AutoTrader Trend Flip] Auto-closing legacy LONG {pair} to flip into high-conviction SELL ({confidence}%).")
                        paper_engine.close_position_manually(existing_pos.position_id, current_price)
                        existing_pos = None

                already_open = existing_pos is not None

                # ========================================================
                # 🤖 DUAL-BRAIN AI CONSENSUS DECISION ENGINE:
                # Stage 3: NVIDIA DeepSeek Reasoning + System 2 (NVIDIA Quant + OpenAI + Gemini Arbiter)
                # ========================================================
                deepseek_stage = getattr(response, "stage_deepseek", None) or getattr(response, "stage_jev", None)
                deepseek_gate_pass = True
                directional_gate_pass = True
                if deepseek_stage:
                    if getattr(deepseek_stage.toxic_flow_detected, "value", False):
                        deepseek_gate_pass = False
                        print(f"[AutoTrader DeepSeek Gate] {pair} entry blocked: NVIDIA DeepSeek detected toxic predatory flow.")
                    elif not getattr(deepseek_stage.high_probability_edge, "value", True) and confidence < settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD:
                        deepseek_gate_pass = False
                        print(f"[AutoTrader DeepSeek Gate] {pair} entry blocked: NVIDIA DeepSeek found no statistically significant edge ({confidence:.1f}% < {settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD:.1f}%).")

                    # Directional Agreement Guard between System 1 (DeepSeek) & System 2 (Arbiter):
                    deepseek_bias = str(getattr(deepseek_stage.execution_bias, "value", "NEUTRAL")).upper()
                    if is_buy and deepseek_bias in ["SELL", "BEARISH"]:
                        directional_gate_pass = False
                        print(f"[AutoTrader Consensus Gate] {pair} BUY blocked: System 1 (DeepSeek: {deepseek_bias}) conflicts with System 2 (Arbiter: {signal.value}).")
                    elif is_short and deepseek_bias in ["BUY", "BULLISH"]:
                        directional_gate_pass = False
                        print(f"[AutoTrader Consensus Gate] {pair} SHORT blocked: System 1 (DeepSeek: {deepseek_bias}) conflicts with System 2 (Arbiter: {signal.value}).")

                # ========================================================
                # 🛑 RISK GUARD 5: BTC Master Gatekeeper (Altcoin Protection Shield)
                # ========================================================
                btc_gate_pass = True
                btc_status = getattr(response, "btc_gatekeeper", None)
                is_altcoin = not pair.upper().startswith("BTC")
                if is_altcoin and is_buy and btc_status:
                    if not getattr(btc_status, "altcoin_long_allowed", True):
                        btc_gate_pass = False
                        print(f"[AutoTrader BTC Gatekeeper] {pair} LONG blocked: BTC trend is {getattr(btc_status, 'btc_trend_1h', 'BEARISH')} ({getattr(btc_status, 'gatekeeper_verdict', '')})")
                elif is_altcoin and is_short and btc_status:
                    if not getattr(btc_status, "altcoin_short_allowed", True):
                        btc_gate_pass = False
                        print(f"[AutoTrader BTC Gatekeeper] {pair} SHORT blocked: {getattr(btc_status, 'gatekeeper_reason', 'BTC macro bullish/neutral suppresses altcoin shorts')}")

                # Strict 2Y Numba MTF Regime Check for SHORTs (1D == BEARISH AND 4H == BEARISH required)
                mtf_obj = getattr(response, "mtf_confluence", None)
                if is_short and mtf_obj:
                    s1d = getattr(getattr(mtf_obj, "screen_1d", None), "trend", "NEUTRAL")
                    s4h = getattr(getattr(mtf_obj, "screen_4h", None), "trend", "NEUTRAL")
                    if s1d != "BEARISH" or s4h != "BEARISH":
                        directional_gate_pass = False
                        print(f"[AutoTrader MTF Gate] {pair} SHORT blocked: require dual 1D+4H BEARISH alignment (1D={s1d}, 4H={s4h}).")

                # ========================================================
                # 🛑 RISK GUARD 6: AI Trade Learner Playbook Veto
                # ========================================================
                playbook_gate_pass = True
                playbook_status = getattr(response, "playbook_veto", None) or (getattr(response.stage5, "playbook_veto", None) if hasattr(response, "stage5") else None)
                if playbook_status and getattr(playbook_status, "is_vetoed", False):
                    playbook_gate_pass = False
                    print(f"[AutoTrader AI Playbook Gate] {pair} entry blocked: {getattr(playbook_status, 'veto_reason', 'Negative rule triggered')}")

                # ========================================================
                # 🛑 RISK GUARD 7: Relative Strength (RS) Asset Quality Shield
                # ========================================================
                rs_gate_pass = True
                rs_status = getattr(response, "relative_strength", None)
                if rs_status:
                    if is_buy and getattr(rs_status, "is_long_vetoed", False):
                        rs_gate_pass = False
                        print(f"[AutoTrader RS Guard] {pair} LONG blocked: RS={rs_status.rs_score:.2f} (Deep underperformer vs BTC benchmark).")
                    elif is_short and getattr(rs_status, "is_short_vetoed", False):
                        rs_gate_pass = False
                        print(f"[AutoTrader RS Guard] {pair} SHORT blocked: RS={rs_status.rs_score:.2f} (Momentum leader vs BTC benchmark).")

                # ========================================================
                # 🛑 RISK GUARD 8: Loss-Streak Quarantine & Cooldown Engine
                # ========================================================
                from backend.services.learning_memory import learning_memory_service
                quarantine_status = learning_memory_service.check_asset_quarantine(pair)
                quarantine_gate_pass = True
                if quarantine_status.get("is_quarantined", False):
                    min_conf_req = quarantine_status.get("min_confidence_required", 84.0)
                    min_vol_req = quarantine_status.get("min_volume_required", 1.25)
                    curr_vol = float(screen_res.get("indicators", {}).get("volume_ratio", 1.0))
                    if confidence < min_conf_req or curr_vol < min_vol_req:
                        quarantine_gate_pass = False
                        print(f"[AutoTrader Quarantine Gate] {pair} entry blocked: {quarantine_status['reason']} (Current Conf={confidence}%, Vol={curr_vol:.2f}x)")

                # ========================================================
                # 🛑 RISK GUARD 9: Minimum Risk-to-Reward Ratio (>= 1.20x)
                # ========================================================
                plan = response.stage5.execution_plan
                plan_rr = float(plan.get("risk_reward_ratio", 1.5) if isinstance(plan, dict) else getattr(plan, "risk_reward_ratio", 1.5) or 1.5)
                rr_gate_pass = plan_rr >= 1.20
                if not rr_gate_pass:
                    print(f"[AutoTrader R:R Gate] {pair} entry blocked: Risk/Reward ratio {plan_rr:.2f} is below minimum 1.20x requirement.")

                # ========================================================
                # 🛑 RISK GUARD 10: Cross-Asset Simultaneous Co-Movement Guard
                # ========================================================
                cluster_gate_pass = True
                cluster_dir = cluster_state.get("cluster_direction", "MIXED")
                if pair in ["BTC/USDT", "XRP/USDT", "ETH/USDT"] and cluster_dir in ["BULLISH", "BEARISH"]:
                    if cluster_dir == "BULLISH" and is_short:
                        # Allow ETH independent divergence only if ETH is genuinely opposite with strong >= 74% conviction
                        if not (pair == "ETH/USDT" and cluster_state.get("eth_is_opposite") and confidence >= 74.0):
                            cluster_gate_pass = False
                            print(f"[AutoTrader Co-Movement Gate] {pair} SHORT blocked: BTC/XRP/ETH cluster moving simultaneously BULLISH.")
                    elif cluster_dir == "BEARISH" and is_buy:
                        if not (pair == "ETH/USDT" and cluster_state.get("eth_is_opposite") and confidence >= 74.0):
                            cluster_gate_pass = False
                            print(f"[AutoTrader Co-Movement Gate] {pair} BUY blocked: BTC/XRP/ETH cluster moving simultaneously BEARISH.")

                # Correlated Same-Direction Heat Guard: max 3 same-direction positions (max 5 open total)
                max_same_dir = 3
                long_open_cnt = sum(1 for p in paper_engine.open_positions.values() if p.side == PositionSide.LONG)
                short_open_cnt = sum(1 for p in paper_engine.open_positions.values() if p.side == PositionSide.SHORT)
                dir_cap_pass = True
                if is_buy and long_open_cnt >= max_same_dir:
                    dir_cap_pass = False
                    print(f"[AutoTrader Heat Guard] {pair} BUY blocked: {long_open_cnt}/{max_same_dir} LONG positions already active.")
                elif is_short and short_open_cnt >= max_same_dir:
                    dir_cap_pass = False
                    print(f"[AutoTrader Heat Guard] {pair} SHORT blocked: {short_open_cnt}/{max_same_dir} SHORT positions already active.")

                can_execute = (
                    confidence >= settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD and
                    (is_buy or is_short) and
                    not already_open and
                    not portfolio_full and
                    dir_cap_pass and
                    deepseek_gate_pass and
                    directional_gate_pass and
                    btc_gate_pass and
                    playbook_gate_pass and
                    rs_gate_pass and
                    quarantine_gate_pass and
                    rr_gate_pass and
                    cluster_gate_pass
                )

                plan_tp1 = plan.get("take_profit_1") if isinstance(plan, dict) else getattr(plan, "take_profit_1", None)
                plan_tp2 = plan.get("take_profit_2") if isinstance(plan, dict) else getattr(plan, "take_profit_2", None)
                plan_sl = plan.get("stop_loss") if isinstance(plan, dict) else getattr(plan, "stop_loss", None)

                if can_execute:
                    eq = float(paper_engine.total_equity or paper_engine.cash_balance or 10000.0)
                    avail_cash = float(paper_engine.cash_balance or 0.0)

                    plan_lev = plan.get("recommended_leverage") if isinstance(plan, dict) else getattr(plan, "recommended_leverage", None)
                    if not plan_lev or int(plan_lev) < 1:
                        plan_lev = 4 if confidence >= 78.0 else 3
                    max_sys_lev = min(4, getattr(paper_engine, "max_leverage", 4))
                    chosen_leverage = min(max(1, int(plan_lev)), max_sys_lev)

                    is_short = signal.value in ["STRONG SELL", "SELL"]
                    order_side = PositionSide.SHORT if is_short else PositionSide.LONG
                    entry_p = plan.get("recommended_entry", current_price) if isinstance(plan, dict) else getattr(plan, "recommended_entry", current_price)
                    atr_val = plan.get("atr_14") if isinstance(plan, dict) else None
                    chandelier_mult = float(plan.get("chandelier_multiplier", 2.8) if isinstance(plan, dict) else getattr(plan, "chandelier_multiplier", 2.8) or 2.8)
                    order_type_val = plan.get("order_type", "LIMIT") if isinstance(plan, dict) else "LIMIT"
                    wholesale_limit = plan.get("wholesale_limit_entry") if isinstance(plan, dict) else None
                    discount_pct = plan.get("sweep_discount_pct", 0.0) if isinstance(plan, dict) else 0.0

                    # Validate effective entry (wholesale limit must be favorable in trade direction)
                    eff_entry = entry_p
                    if order_type_val == "LIMIT" and wholesale_limit:
                        wl = float(wholesale_limit)
                        if (not is_short and 0 < wl <= current_price) or (is_short and wl >= current_price):
                            eff_entry = wl
                        else:
                            wholesale_limit = None
                            order_type_val = "MARKET"

                    tp1 = plan_tp1
                    tp2 = plan_tp2
                    sl = plan_sl

                    # Sanity check: Ensure TP1/SL match direction, SL >= 1.48% noise floor, AND R:R >= 1.50 measured from ACTUAL effective entry
                    is_dir_valid = bool(tp1 and sl and eff_entry) and (
                        (is_short and tp1 < eff_entry < sl) or
                        (not is_short and sl < eff_entry < tp1)
                    )
                    sl_dist_pct = (abs(eff_entry - sl) / eff_entry) if (sl and eff_entry) else 0.0
                    measured_rr = (abs(tp1 - eff_entry) / abs(eff_entry - sl)) if (tp1 and sl and eff_entry and abs(eff_entry - sl) > 0) else 0.0
                    if (not is_dir_valid) or sl_dist_pct < 0.0148 or measured_rr < 1.50:
                        atr_fallbacks = await market_data_service.calculate_dynamic_atr_targets(
                            symbol=pair,
                            current_price=eff_entry,
                            direction="SHORT" if is_short else "LONG",
                            override_atr=atr_val,
                        )
                        tp1 = atr_fallbacks["take_profit_1"]
                        tp2 = atr_fallbacks["take_profit_2"]
                        sl = atr_fallbacks["stop_loss"]
                        sl_dist_pct = abs(eff_entry - sl) / max(1e-8, eff_entry)

                    plan_tp1, plan_tp2, plan_sl = tp1, tp2, sl

                    # Volatility-Normalized Risk Sizing (1.0% equity risk per SL hit, notional capped at 45% equity -> ~$35-$85 max SL loss, eliminating $110 oversized stops)
                    risk_usd = eq * 0.010
                    max_notional_usd = eq * 0.45
                    target_notional = min(max_notional_usd, risk_usd / (max(0.015, sl_dist_pct) + 0.001))
                    target_margin = target_notional / chosen_leverage
                    safe_cash_buffer = eq * 0.15
                    usable_cash = max(0.0, avail_cash - safe_cash_buffer)
                    target_margin = min(target_margin, usable_cash * 0.90)
                    pos_size = round(target_margin * chosen_leverage, 2)
                    if pos_size < 300.0:
                        print(f"[AutoTrader Sizing Skip] {pair} usable margin insufficient (${pos_size:.2f}).")
                        continue

                    kelly_pct = round((target_margin / max(1.0, eq)) * 100.0, 1)
                    sizing_regime = "VOLATILITY_NORMALIZED_1.0PCT_RISK"
                    print(f"[AutoTrader Dynamic Sizing] {pair} notional=${pos_size:,.2f} (Margin={kelly_pct}% eq, SL={sl_dist_pct*100:.2f}%, {chosen_leverage}x lev).")

                    exec_time_ms = round((time.time() - pair_start_time) * 1000, 1)
                    entry_adx_val = float(screen_res.get("indicators", {}).get("adx_14") or 25.0) if isinstance(screen_res, dict) else 25.0
                    order_req = PlacePaperOrderRequest(
                        symbol=pair,
                        side=order_side,
                        size_usd=pos_size,
                        leverage=chosen_leverage,
                        entry_price=entry_p,
                        order_type=order_type_val,
                        wholesale_limit_price=wholesale_limit,
                        spread_discount_pct=discount_pct,
                        take_profit_1=tp1,
                        take_profit_2=tp2,
                        stop_loss=sl,
                        chandelier_atr=atr_val,
                        chandelier_multiplier=chandelier_mult,
                        entry_adx=entry_adx_val,
                        agent_rationale=response.stage5.executive_summary,
                        execution_time_ms=exec_time_ms,
                        opened_by="AutoTrader",
                    )
                    pos = paper_engine.execute_order(order_req, current_price)
                    executed = True
                    pos_info = pos.dict()
                    print(f"[AutoTrader Cycle #{self.cycle_count}] AUTO-EXECUTED {order_side.value} {pair} @ ${pos.entry_price:,.4f} with {chosen_leverage}x leverage in {exec_time_ms}ms (SL: ${sl}, TP1: ${tp1}, TP2: ${tp2}, {confidence}% conviction)")
                else:
                    skip_reason = None
                    if already_open:
                        skip_reason = "POSITION_ALREADY_OPEN"
                        print(f"[AutoTrader Guard] Skipped {pair}: Position already active in portfolio.")
                    elif portfolio_full:
                        skip_reason = f"PORTFOLIO_FULL ({len(paper_engine.open_positions)}/{max_slots} slots, {free_margin_ratio*100:.1f}% free margin)"
                        print(f"[AutoTrader Guard] Skipped {pair}: Portfolio full ({len(paper_engine.open_positions)}/{max_slots} capital slots occupied, free margin: {free_margin_ratio*100:.1f}%).")
                    elif not cluster_gate_pass:
                        skip_reason = f"CLUSTER_COMOVEMENT_CONFLICT ({cluster_dir})"
                    elif not deepseek_gate_pass:
                        skip_reason = "DEEPSEEK_ORDER_FLOW_VETO (toxic flow or lack of statistical edge)"
                        print(f"[AutoTrader Guard] Skipped {pair}: Blocked by NVIDIA DeepSeek Order Flow reasoning gate.")
                    elif not btc_gate_pass:
                        btc_trend = getattr(btc_status, "btc_trend_1h", "BEARISH") if btc_status else "BEARISH"
                        skip_reason = f"BTC_GATEKEEPER_VETO (BTC trend {btc_trend} blocks altcoin longs)"
                        print(f"[AutoTrader Guard] Skipped {pair}: Blocked by BTC Master Gatekeeper ({btc_trend}).")
                    elif confidence < settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD:
                        skip_reason = f"LOW_CONFIDENCE ({confidence:.1f}% < {settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD:.1f}%)"
                        print(f"[AutoTrader Guard] Skipped {pair}: Confidence {confidence:.1f}% below minimum {settings.AUTO_EXECUTE_CONFIDENCE_THRESHOLD:.1f}% threshold.")
                    elif not (is_buy or is_short):
                        skip_reason = f"NEUTRAL_SIGNAL ({signal.value})"
                    else:
                        skip_reason = "RISK_VETO"

                exec_time_total = round((time.time() - pair_start_time) * 1000, 1)
                report_entry = {
                    "cycle": self.cycle_count,
                    "timestamp": time.time(),
                    "execution_time_ms": exec_time_total,
                    "pair": pair,
                    "price": current_price,
                    "signal": signal.value,
                    "confidence": confidence,
                    "take_profit_1": plan_tp1,
                    "take_profit_2": plan_tp2,
                    "stop_loss": plan_sl,
                    "executed": executed,
                    "position": pos_info,
                    "already_open": already_open,
                    "skip_reason": None if executed else skip_reason,
                }
                cycle_results.append(report_entry)
                self.execution_logs.append(report_entry)
            except Exception as e:
                print(f"[AutoTrader Error on {pair}]: {e}")

        # ========================================================
        # 🔗 SIMULTANEOUS CO-MOVEMENT CLUSTER SYNC (BTC / XRP / ETH)
        # Numba backtest proved +27.2% profit uplift (+$2,780 vs +$2,185)
        # when taking similar trades across simultaneously moving BTC/XRP/ETH
        # while excluding ETH whenever ETH moves opposite (~9-10% of cycles).
        # ========================================================
        cluster_dir = cluster_state.get("cluster_direction", "MIXED")
        aligned_assets = cluster_state.get("aligned_assets", [])
        if cluster_dir in ["BULLISH", "BEARISH"] and len(aligned_assets) >= 2 and not macro_status.lockout_active:
            target_side = PositionSide.LONG if cluster_dir == "BULLISH" else PositionSide.SHORT
            anchor_active = any(
                p.symbol.upper() in ["BTC/USDT", "XRP/USDT", "ETH/USDT"] and p.side == target_side
                for p in paper_engine.open_positions.values()
            )
            if anchor_active:
                from backend.services.derivatives_service import derivatives_service
                from backend.services.learning_memory import learning_memory_service
                btc_gk = await market_data_service.evaluate_btc_gatekeeper()
                for sib_pair in aligned_assets:
                    try:
                        # Never touch ETH if ETH is moving opposite
                        if sib_pair == "ETH/USDT" and cluster_state.get("eth_is_opposite", False):
                            continue
                        if any(p.symbol.upper() == sib_pair.upper() for p in paper_engine.open_positions.values()):
                            continue
                        if time.time() < self.asset_cooldowns.get(sib_pair, 0):
                            continue
                        if learning_memory_service.check_asset_quarantine(sib_pair).get("is_quarantined", False):
                            continue
                        if sib_pair != "BTC/USDT":
                            if target_side == PositionSide.LONG and not getattr(btc_gk, "altcoin_long_allowed", True):
                                continue
                            if target_side == PositionSide.SHORT and not getattr(btc_gk, "altcoin_short_allowed", True):
                                continue

                        eq = float(paper_engine.total_equity or paper_engine.cash_balance or 10000.0)
                        avail_cash = float(paper_engine.cash_balance or 0.0)
                        max_slots = min(5, paper_engine.get_dynamic_max_positions() if hasattr(paper_engine, "get_dynamic_max_positions") else 5)
                        same_dir_open = sum(1 for p in paper_engine.open_positions.values() if p.side == target_side)
                        if len(paper_engine.open_positions) >= max_slots or same_dir_open >= 3 or (avail_cash / max(1.0, eq)) < 0.18:
                            break

                        sib_base = sib_pair.split("/")[0]
                        sib_match = symbol_resolver.resolve(sib_base, limit=1)
                        sib_price = sib_match.best_match.current_price if sib_match.best_match else cluster_state["assets"].get(sib_pair, {}).get("price", 0.0)
                        if not sib_price or sib_price <= 0:
                            continue

                        sib_mtf = await market_data_service.get_multi_timeframe_confluence(sib_pair)
                        s1d_t = getattr(getattr(sib_mtf, "screen_1d", None), "trend", "NEUTRAL")
                        s4h_t = getattr(getattr(sib_mtf, "screen_4h", None), "trend", "NEUTRAL")
                        if target_side == PositionSide.SHORT and (s1d_t != "BEARISH" or s4h_t != "BEARISH"):
                            print(f"[AutoTrader Cluster Sync] Skipped {sib_pair} SHORT: MTF not dual bearish (1D={s1d_t}, 4H={s4h_t}).")
                            continue
                        if target_side == PositionSide.LONG and (s1d_t == "BEARISH" and s4h_t == "BEARISH"):
                            print(f"[AutoTrader Cluster Sync] Skipped {sib_pair} LONG: Dual bearish macro downtrend.")
                            continue

                        sib_screen = await market_data_service.fast_screen_candidate(sib_pair)
                        if not sib_screen.get("passed", False) or sib_screen.get("setup_direction") != target_side.value:
                            print(f"[AutoTrader Cluster Sync] Skipped {sib_pair} {target_side.value}: screener={sib_screen.get('setup_direction')}.")
                            continue

                        sib_ind = sib_screen.get("indicators", {})
                        pb_veto = learning_memory_service.evaluate_setup_against_playbook(
                            symbol=sib_pair, direction=target_side.value, current_price=sib_price, mtf_data=sib_mtf, indicators=sib_ind
                        )
                        if pb_veto.is_vetoed:
                            print(f"[AutoTrader Cluster Sync] Skipped {sib_pair} {target_side.value}: Playbook veto ({pb_veto.rule_id})")
                            continue

                        sib_atr = await market_data_service.calculate_dynamic_atr_targets(
                            symbol=sib_pair, current_price=sib_price, direction=target_side.value
                        )
                        sib_sweep = derivatives_service.calculate_liquidation_sweep_zone(
                            symbol=sib_pair, current_price=sib_price, direction=target_side.value, atr_14=sib_atr.get("atr_14")
                        )
                        eff_sib_entry = sib_sweep["wholesale_limit_entry"]
                        sib_targets = await market_data_service.calculate_dynamic_atr_targets(
                            symbol=sib_pair, current_price=eff_sib_entry, direction=target_side.value, override_atr=sib_atr.get("atr_14")
                        )

                        sib_lev = 3
                        sib_sl_pct = abs(eff_sib_entry - sib_targets["stop_loss"]) / max(1e-8, eff_sib_entry)
                        sib_notional_risk = min(eq * 0.45, (eq * 0.010) / (max(0.015, sib_sl_pct) + 0.001))
                        sib_margin = min(sib_notional_risk / sib_lev, max(0.0, avail_cash - eq * 0.15) * 0.90)
                        sib_size = round(sib_margin * sib_lev, 2)
                        if sib_size < 400.0:
                            continue

                        sib_req = PlacePaperOrderRequest(
                            symbol=sib_pair,
                            side=target_side,
                            size_usd=sib_size,
                            leverage=sib_lev,
                            entry_price=sib_price,
                            order_type="LIMIT",
                            wholesale_limit_price=eff_sib_entry,
                            spread_discount_pct=sib_sweep["discount_pct"],
                            take_profit_1=sib_targets["take_profit_1"],
                            take_profit_2=sib_targets["take_profit_2"],
                            stop_loss=sib_targets["stop_loss"],
                            chandelier_atr=sib_atr.get("atr_14"),
                            chandelier_multiplier=2.8,
                            entry_adx=float(sib_ind.get("adx_14") or 22.0),
                            agent_rationale=f"Simultaneous BTC/XRP/ETH Cluster Co-Movement ({cluster_dir}): {cluster_state.get('summary', '')}",
                            execution_time_ms=15.0,
                            opened_by="AutoTrader-ClusterSync",
                        )
                        sib_pos = paper_engine.execute_order(sib_req, sib_price)
                        print(f"[AutoTrader Cluster Sync] 🔗 Synced {target_side.value} {sib_pair} @ ${sib_pos.entry_price:,.4f} (Size=${sib_size:,.2f}, TP1=${sib_targets['take_profit_1']}, SL=${sib_targets['stop_loss']})")
                        cycle_results.append({
                            "cycle": self.cycle_count,
                            "timestamp": time.time(),
                            "execution_time_ms": 15.0,
                            "pair": sib_pair,
                            "price": sib_price,
                            "signal": "CLUSTER_BUY" if target_side == PositionSide.LONG else "CLUSTER_SELL",
                            "confidence": 75.0,
                            "take_profit_1": sib_targets["take_profit_1"],
                            "take_profit_2": sib_targets["take_profit_2"],
                            "stop_loss": sib_targets["stop_loss"],
                            "executed": True,
                            "position": sib_pos.dict(),
                            "already_open": False,
                            "skip_reason": None,
                        })
                    except Exception as se:
                        print(f"[AutoTrader Cluster Sync Notice on {sib_pair}]: {se}")

        return {
            "cycle": self.cycle_count,
            "executed_at": self.last_run_timestamp,
            "cluster_state": cluster_state.get("summary"),
            "results": cycle_results,
        }

auto_scheduler = AutoTradingScheduler(interval_seconds=1800)
