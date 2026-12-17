import asyncio
import os
import sys
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.agents.stage1_gemini_vision import _to_mtf_schema, run_stage1_gemini_vision
from backend.agents.stage5_gemini_arbiter import run_stage5_gemini_arbiter
from backend.models.schemas import (
    EvolvingTradingRule,
    SignalAction,
    Stage1GeminiVisionResult,
    Stage2NewsSentimentResult,
    Stage3NvidiaNimResult,
    Stage4OpenAIRiskResult,
    TechnicalPattern,
)
from backend.services.learning_memory import learning_memory_service
from backend.services.market_data import MultiTimeframeConfluence, TimeframeScreen, market_data_service


def _make_screen(tf: str, trend: str, cross: str = "NONE"):
    return TimeframeScreen(
        timeframe=tf,
        trend=trend,
        trend_description=f"{tf} {trend}",
        rsi_14=55.0 if trend == "BULLISH" else 42.0,
        rsi_condition="Bullish Expansion" if trend == "BULLISH" else "Bearish Distribution",
        ema_20=50000.0,
        ema_50=49500.0 if trend == "BULLISH" else 50500.0,
        ema_alignment="Golden Alignment (20>50>200)" if trend == "BULLISH" else "Death Alignment (20<50<200)",
        key_demand_zone=(49000.0, 49500.0),
        key_supply_zone=(50500.0, 51000.0),
        structure_signal="Bullish BOS" if trend == "BULLISH" else "Bearish BOS",
        volatility_atr=500.0,
        fresh_ema_cross=cross,
        summary=f"{tf} {trend}",
    )


def _make_mtf(symbol: str, trend_1d: str, trend_4h: str, trend_15m: str, cross_4h: str = "NONE"):
    direction = "NEUTRAL"
    if trend_1d == "BULLISH" and trend_4h == "BULLISH":
        direction = "LONG"
    elif trend_1d == "BEARISH" and trend_4h == "BEARISH":
        direction = "SHORT"
    return MultiTimeframeConfluence(
        symbol=symbol,
        current_price=50000.0,
        screen_1d=_make_screen("1D", trend_1d),
        screen_4h=_make_screen("4H", trend_4h, cross=cross_4h),
        screen_15m=_make_screen("15M", trend_15m),
        alignment_score="2/3 PARTIAL CONFLUENCE",
        confluence_direction=direction,
        confluence_confidence=78.0,
        counter_trend_warning=False,
        recommended_action="TEST",
    )


async def test_fast_screener_never_flips_overbought_bull_to_short():
    klines = []
    p = 100.0
    for i in range(100):
        o = p
        c = p * 1.006
        h = c * 1.003
        l = o * 0.998
        klines.append([1700000000000 + i * 3600000, o, h, l, c, 1000.0])
        p = c
    with patch.object(market_data_service, "fetch_klines", new=AsyncMock(return_value=klines)):
        res = await market_data_service.fast_screen_candidate("BTC/USDT")
    assert res["setup_direction"] != "SHORT", f"Bullish rally must never flip SHORT: {res}"


async def test_btc_gatekeeper_blocks_alt_shorts_in_bull_trend():
    klines_bull = []
    p = 50000.0
    for i in range(55):
        p *= 1.004
        klines_bull.append([1700000000000 + i * 3600000, p * 0.998, p * 1.002, p * 0.997, p, 1000.0])
    market_data_service._cache.pop("btc_gatekeeper", None)
    with patch.object(market_data_service, "fetch_klines", new=AsyncMock(return_value=klines_bull)):
        gk = await market_data_service.check_btc_gatekeeper()
    assert gk.altcoin_long_allowed is True
    assert gk.altcoin_short_allowed is False


async def test_stage5_blocks_counter_trend_short_and_un_inverts_ema_cross():
    s2 = Stage2NewsSentimentResult(
        agent_name="News",
        model="m",
        latency_ms=10,
        sentiment_label="BEARISH",
        sentiment_score=25.0,
        news_gist="Bearish flows",
        key_catalysts=[],
        macro_narrative="Bearish macro",
        articles=[],
        source_sentiment_breakdown={},
    )
    s3 = Stage3NvidiaNimResult(
        agent_name="Quant",
        model="m",
        latency_ms=10,
        stress_test_score=85.0,
        risk_reward_ratio=2.0,
        atr_volatility={"atr_pct": 1.0},
        monte_carlo_win_rate=70.0,
        liquidity_depth_rating="DEEP",
        verdict="APPROVED",
        mathematical_proof="R:R positive",
    )
    s4 = Stage4OpenAIRiskResult(
        agent_name="Risk",
        model="m",
        latency_ms=10,
        liquidity_sweep_risk="LOW",
        false_breakout_probability=15.0,
        order_block_status="VALID",
        critique_of_gemini="Aligned",
        critique_of_nvidia="Aligned",
        safety_score=85.0,
    )
    acct = {"cash_balance": 10000.0, "total_equity": 10000.0, "open_positions": []}

    mtf_1d_bear_4h_bull = _make_mtf("BTC/USDT", "BEARISH", "BULLISH", "BEARISH")
    s1_short = Stage1GeminiVisionResult(
        agent_name="Vision",
        model="m",
        latency_ms=10,
        patterns=[TechnicalPattern(name="Breakdown", type="reversal_breakdown", timeframe="1H", reliability=80.0, description="Bear")],
        key_levels=[],
        rsi_status={"value": 45.0, "condition": "neutral", "signal": "SELL"},
        volume_analysis="Bearish",
        initial_thesis={"direction": "SHORT", "confidence": 80.0, "suggested_entry": 50000.0, "take_profit_1": 48800.0, "take_profit_2": 45600.0, "stop_loss": 50800.0},
        multi_timeframe_confluence=_to_mtf_schema(mtf_1d_bear_4h_bull),
    )

    atr_short = {"take_profit_1": 48800.0, "take_profit_2": 45600.0, "stop_loss": 50800.0, "atr_14": 500.0, "atr_pct": 1.0, "volatility_regime": "Normal", "risk_reward_tp1": 1.5}
    with patch("backend.services.market_data.market_data_service.calculate_dynamic_atr_targets", new=AsyncMock(return_value=atr_short)), \
         patch("backend.agents.stage5_gemini_arbiter.settings.GEMINI_API_KEY", ""), \
         patch("backend.agents.stage5_gemini_arbiter.settings.NVIDIA_API_KEY", ""), \
         patch("backend.services.offline_ml_engine.offline_ml_engine.predict_setup", return_value={"available": False}):
        out_veto, _ = await run_stage5_gemini_arbiter(
            "BTC/USDT", s1_short, s2, s3, s4, 50000.0, acct,
            timeframe="1H", derivatives_data={"funding_rate_8h_pct": 0.0, "predatory_liquidation_risk": "LOW", "cvd_divergence": "NEUTRAL"},
        )
    assert out_veto.consensus_signal == SignalAction.HOLD, f"Expected HOLD when 4H=BULLISH for SHORT, got {out_veto.consensus_signal}"

    # Verify Golden Cross boosts LONG over Death Cross LONG (un-inverted!)
    s2_bull = Stage2NewsSentimentResult(
        agent_name="News", model="m", latency_ms=10, sentiment_label="BULLISH", sentiment_score=78.0,
        news_gist="Bullish flows", key_catalysts=[], macro_narrative="Bullish", articles=[], source_sentiment_breakdown={},
    )
    atr_long = {"take_profit_1": 51200.0, "take_profit_2": 54400.0, "stop_loss": 49200.0, "atr_14": 500.0, "atr_pct": 1.0, "volatility_regime": "Normal", "risk_reward_tp1": 1.5}
    s1_golden = Stage1GeminiVisionResult(
        agent_name="Vision", model="m", latency_ms=10,
        patterns=[TechnicalPattern(name="Breakout", type="bullish_continuation", timeframe="1H", reliability=85.0, description="Bull")],
        key_levels=[], rsi_status={"value": 58.0, "condition": "bullish_expansion", "signal": "BUY"}, volume_analysis="Bullish",
        initial_thesis={"direction": "LONG", "confidence": 80.0, "suggested_entry": 50000.0, "take_profit_1": 51200.0, "take_profit_2": 54400.0, "stop_loss": 49200.0},
        multi_timeframe_confluence=_to_mtf_schema(_make_mtf("BTC/USDT", "BULLISH", "BULLISH", "BULLISH", cross_4h="FRESH_GOLDEN_CROSS_20_ABOVE_50")),
    )
    s1_death = Stage1GeminiVisionResult(
        agent_name="Vision", model="m", latency_ms=10,
        patterns=[TechnicalPattern(name="Breakout", type="bullish_continuation", timeframe="1H", reliability=85.0, description="Bull")],
        key_levels=[], rsi_status={"value": 58.0, "condition": "bullish_expansion", "signal": "BUY"}, volume_analysis="Bullish",
        initial_thesis={"direction": "LONG", "confidence": 80.0, "suggested_entry": 50000.0, "take_profit_1": 51200.0, "take_profit_2": 54400.0, "stop_loss": 49200.0},
        multi_timeframe_confluence=_to_mtf_schema(_make_mtf("BTC/USDT", "BULLISH", "BULLISH", "BULLISH", cross_4h="FRESH_DEATH_CROSS_20_BELOW_50")),
    )
    with patch("backend.services.market_data.market_data_service.calculate_dynamic_atr_targets", new=AsyncMock(return_value=atr_long)), \
         patch("backend.agents.stage5_gemini_arbiter.settings.GEMINI_API_KEY", ""), \
         patch("backend.agents.stage5_gemini_arbiter.settings.NVIDIA_API_KEY", ""), \
         patch("backend.services.offline_ml_engine.offline_ml_engine.predict_setup", return_value={"available": False}):
        out_golden, _ = await run_stage5_gemini_arbiter(
            "BTC/USDT", s1_golden, s2_bull, s3, s4, 50000.0, acct, timeframe="1H", derivatives_data={"funding_rate_8h_pct": 0.0, "predatory_liquidation_risk": "LOW", "cvd_divergence": "NEUTRAL"}
        )
        out_death, _ = await run_stage5_gemini_arbiter(
            "BTC/USDT", s1_death, s2_bull, s3, s4, 50000.0, acct, timeframe="1H", derivatives_data={"funding_rate_8h_pct": 0.0, "predatory_liquidation_risk": "LOW", "cvd_divergence": "NEUTRAL"}
        )
    assert out_golden.consensus_confidence > out_death.consensus_confidence, (
        f"Golden Cross LONG ({out_golden.consensus_confidence}) must score higher than Death Cross LONG ({out_death.consensus_confidence})"
    )


async def test_stage1_fallback_no_counter_trend_short():
    mtf = _make_mtf("BTC/USDT", "BEARISH", "NEUTRAL", "BEARISH")
    acct = {"cash_balance": 10000.0, "total_equity": 10000.0, "open_positions": []}
    atr_fb = {"take_profit_1": 51200.0, "take_profit_2": 54400.0, "stop_loss": 49200.0, "atr_14": 500.0, "atr_pct": 1.0, "volatility_regime": "Normal", "risk_reward_tp1": 1.5}
    with patch("backend.agents.stage1_gemini_vision.settings.GEMINI_API_KEY", ""), \
         patch("backend.agents.stage1_gemini_vision.settings.NVIDIA_API_KEY", ""), \
         patch("backend.agents.stage1_gemini_vision.market_data_service.get_multi_timeframe_confluence", new=AsyncMock(return_value=mtf)), \
         patch("backend.agents.stage1_gemini_vision.market_data_service.get_monthly_candles_summary", new=AsyncMock(return_value="summary")), \
         patch("backend.agents.stage1_gemini_vision.market_data_service.calculate_dynamic_atr_targets", new=AsyncMock(return_value=atr_fb)):
        res, _ = await run_stage1_gemini_vision("BTC/USDT", "1H", "", 50000.0, acct)
    assert res.initial_thesis["direction"] == "NEUTRAL", f"Must not force SHORT when 4H is NEUTRAL, got {res.initial_thesis['direction']}"


def test_playbook_rule_filter_and_mtf_short_veto():
    bad_price = EvolvingTradingRule(
        rule_id="bad1", rule_text="IF BNB/USDT trades above $452.00 AND RSI > 70 THEN initiate SHORT",
        rule_type="REPLICATE_EDGE", target_asset="BNB", win_rate_impact="-1%", sample_size=1, created_at=1.0
    )
    bad_fade = EvolvingTradingRule(
        rule_id="bad2", rule_text="IF ADA/USDT is within 2% of 20-EMA AND RSI(14) > 60 THEN initiate SHORT",
        rule_type="REPLICATE_EDGE", target_asset="ADA", win_rate_impact="-1%", sample_size=1, created_at=1.0
    )
    good_stop = EvolvingTradingRule(
        rule_id="good1", rule_text="Never enter LONG breakout near resistance without 1H volume confirmation.",
        rule_type="AVOID_TRAP", target_asset="ALL", win_rate_impact="+5%", sample_size=5, created_at=1.0
    )
    assert not learning_memory_service._is_valid_playbook_rule(bad_price)
    assert not learning_memory_service._is_valid_playbook_rule(bad_fade)
    assert learning_memory_service._is_valid_playbook_rule(good_stop)

    mtf_bull_4h = _make_mtf("ETH/USDT", "BEARISH", "BULLISH", "BEARISH")
    veto = learning_memory_service.evaluate_setup_against_playbook("ETH/USDT", "SHORT", current_price=2500.0, mtf_data=mtf_bull_4h)
    assert veto.is_vetoed and veto.rule_id == "learn_001"


async def test_manual_close_api_and_btc_reload_and_adaptive_tp1_formula():
    from pathlib import Path
    from backend.api.routes_paper import ClosePaperPositionRequest, close_position
    from backend.models.schemas import PlacePaperOrderRequest, PositionSide
    from backend.services.gemini_guard import GeminiQuotaGuard, NvidiaQuotaGuard
    from backend.services.paper_engine import VirtualPaperEngine, paper_engine

    # 1. Verify latest model cascades include nemotron-3-ultra and working Gemini 3/4 models
    assert "nvidia/nemotron-3-ultra-550b-a55b" in NvidiaQuotaGuard.FLAGSHIP_CASCADE
    assert "nvidia/nemotron-3.5-super-vl-120b-a12b" not in NvidiaQuotaGuard.DEPRECATED_MODELS
    assert GeminiQuotaGuard.DEFAULT_CASCADE_ORDER[0] == "gemini-3.1-flash-lite-preview"

    # 2. Verify BTC position < $70k survives _load_from_disk without silent margin loss
    tmp_path = Path("/tmp/test_manual_close_and_btc_reload.json")
    if tmp_path.exists():
        tmp_path.unlink()
    eng = VirtualPaperEngine(account_id="test_fix", storage_file=tmp_path)
    eng.initialize(initial_balance=10000.0, quote_currency="USDT")

    btc_pos = eng.execute_order(
        PlacePaperOrderRequest(
            symbol="BTC/USDT",
            side=PositionSide.LONG,
            size_usd=1500.0,
            leverage=3,
            entry_price=46000.0,
            take_profit_1=47500.0,
            take_profit_2=52000.0,
            stop_loss=45100.0,
            chandelier_atr=800.0,
            entry_adx=38.0,
        ),
        current_market_price=46000.0,
    )
    eng_reloaded = VirtualPaperEngine(account_id="test_fix", storage_file=tmp_path)
    assert btc_pos.position_id in eng_reloaded.open_positions, "Real BTC <$70k position must not be dropped on restart!"

    # 3. Verify adaptive TP1 close formula: high volatility / chop takes larger % than strong ADX trend
    chop_pos = btc_pos.model_copy(update={"chandelier_atr": 1400.0, "entry_adx": 16.0})
    trend_pos = btc_pos.model_copy(update={"chandelier_atr": 600.0, "entry_adx": 42.0})
    s_chop = eng_reloaded.calculate_adaptive_tp1_partial_scale(chop_pos)["partial_ratio"]
    s_trend = eng_reloaded.calculate_adaptive_tp1_partial_scale(trend_pos)["partial_ratio"]
    assert 0.20 <= s_trend < s_chop <= 0.50, f"Expected s_trend ({s_trend}) < s_chop ({s_chop}) within [0.20, 0.50]"

    # 4. Verify backend /api/paper-trading/close removes open position & reconciles cash accurately
    orig_engine_state = (dict(paper_engine.open_positions), list(paper_engine.trade_history), paper_engine.cash_balance, paper_engine.storage_file)
    try:
        paper_engine.storage_file = Path("/tmp/test_route_close_paper.json")
        paper_engine.initialize(10000.0, "USDT")
        opened = paper_engine.execute_order(
            PlacePaperOrderRequest(symbol="ETH/USDT", side=PositionSide.LONG, size_usd=900.0, leverage=3, entry_price=1400.0),
            current_market_price=1400.0,
        )
        assert opened.position_id in paper_engine.open_positions
        with patch("backend.api.routes_paper.symbol_resolver.refresh_live_binance_prices"), \
             patch("backend.api.routes_paper.symbol_resolver.resolve") as mock_res:
            mock_res.return_value.best_match.current_price = 1450.0
            state = await close_position(ClosePaperPositionRequest(position_id=opened.position_id))
        assert len(state.open_positions) == 0
        assert state.cash_balance > 10000.0
        assert state.realized_pnl > 0.0
    finally:
        paper_engine.open_positions, paper_engine.trade_history, paper_engine.cash_balance, paper_engine.storage_file = orig_engine_state
