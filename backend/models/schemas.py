import math
import re
import time
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator

_SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,12}(/[A-Z0-9]{2,8})?$")


def validate_clean_symbol(v: str) -> str:
    if not isinstance(v, str):
        raise ValueError("symbol must be a string")
    s = v.strip().upper()
    if len(s) > 24 or "://" in s or "\n" in s or "\r" in s or not _SYMBOL_RE.match(s):
        raise ValueError("Invalid crypto trading symbol format")
    return s


def validate_finite_float(v: Optional[float], min_val: Optional[float] = None, max_val: Optional[float] = None) -> Optional[float]:
    if v is None:
        return v
    if not math.isfinite(v):
        raise ValueError("Numeric value must be finite (no NaN or Infinity)")
    if min_val is not None and v < min_val:
        raise ValueError(f"Numeric value must be >= {min_val}")
    if max_val is not None and v > max_val:
        raise ValueError(f"Numeric value must be <= {max_val}")
    return v

class SignalAction(str, Enum):
    STRONG_BUY = "STRONG BUY"
    BUY = "BUY"
    HOLD = "HOLD"
    SELL = "SELL"
    STRONG_SELL = "STRONG SELL"

class PositionSide(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"

class OrderStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"

# 1. Fuzzy Search Schemas
class MatchedSymbol(BaseModel):
    symbol: str
    pair: str
    base_asset: str
    quote_asset: str
    exchange: str
    match_score: float
    current_price: float
    change_24h: float
    high_24h: Optional[float] = None
    low_24h: Optional[float] = None
    volume_24h: str

class SymbolSearchRequest(BaseModel):
    query: str
    preferred_quote: Optional[str] = "USDT"
    limit: Optional[int] = 6

    @field_validator("query")
    @classmethod
    def _clean_query(cls, v: str) -> str:
        s = (v or "").strip()
        if not s or len(s) > 24 or "://" in s or "\n" in s or "\r" in s or s.startswith("/"):
            raise ValueError("Invalid search query")
        return s

class SymbolSearchResponse(BaseModel):
    query: str
    best_match: Optional[MatchedSymbol] = None
    results: List[MatchedSymbol] = []

# 2. Virtual Paper Trading Schemas
class PlacePaperOrderRequest(BaseModel):
    symbol: str
    side: PositionSide = PositionSide.LONG
    size_usd: float = 800.0
    leverage: int = 3
    entry_price: Optional[float] = None
    take_profit_1: Optional[float] = None
    take_profit_2: Optional[float] = None
    stop_loss: Optional[float] = None
    chandelier_atr: Optional[float] = None
    chandelier_multiplier: Optional[float] = 2.5
    entry_adx: Optional[float] = None
    order_type: str = "MARKET"  # "MARKET" or "LIMIT"
    wholesale_limit_price: Optional[float] = None
    spread_discount_pct: Optional[float] = None
    agent_rationale: Optional[str] = None
    execution_time_ms: Optional[float] = None
    opened_by: Optional[str] = "AutoTrader"

    @field_validator("symbol")
    @classmethod
    def _v_symbol(cls, v: str) -> str:
        return validate_clean_symbol(v)

    @field_validator("size_usd")
    @classmethod
    def _v_size(cls, v: float) -> float:
        return validate_finite_float(v, min_val=1.0, max_val=1_000_000.0)

    @field_validator("leverage")
    @classmethod
    def _v_lev(cls, v: int) -> int:
        if v < 1 or v > 50:
            raise ValueError("leverage must be between 1 and 50")
        return v

    @field_validator("entry_price", "take_profit_1", "take_profit_2", "stop_loss", "chandelier_atr", "wholesale_limit_price")
    @classmethod
    def _v_opt_prices(cls, v: Optional[float]) -> Optional[float]:
        return validate_finite_float(v, min_val=1e-8, max_val=100_000_000.0)

    @field_validator("chandelier_multiplier", "spread_discount_pct", "execution_time_ms")
    @classmethod
    def _v_opt_nums(cls, v: Optional[float]) -> Optional[float]:
        return validate_finite_float(v, min_val=0.0, max_val=1_000_000.0)

class PaperPosition(BaseModel):
    position_id: str
    symbol: str
    side: PositionSide
    entry_price: float
    current_price: float
    size_usd: float
    quantity: float
    leverage: int
    margin_used: float
    liquidation_price: float
    take_profit_1: Optional[float] = None
    take_profit_2: Optional[float] = None
    stop_loss: Optional[float] = None
    highest_price_seen: Optional[float] = None
    lowest_price_seen: Optional[float] = None
    trailing_stop_active: bool = False
    chandelier_atr: Optional[float] = None
    chandelier_multiplier: float = 2.5
    entry_adx: Optional[float] = None
    tp1_hit_price: Optional[float] = None
    order_type: str = "MARKET"
    wholesale_entry_sniper: bool = False
    spread_savings_usd: float = 0.0
    accrued_funding_usd: float = 0.0
    funding_carry_apr: float = 0.0
    unrealized_pnl: float = 0.0
    unrealized_pnl_pct: float = 0.0
    entry_fee_paid: float = 0.0
    exchange_model: str = "Binance (USD: 0.10%)"
    opened_at: float
    opened_at_iso: Optional[str] = None
    execution_time_ms: Optional[float] = None
    opened_by: Optional[str] = "AutoTrader"
    status: OrderStatus = OrderStatus.OPEN

class PaperTradeRecord(BaseModel):
    trade_id: str
    symbol: str
    side: PositionSide
    entry_price: float
    exit_price: float
    take_profit_1: Optional[float] = None
    take_profit_2: Optional[float] = None
    stop_loss: Optional[float] = None
    size_usd: float
    leverage: int
    realized_pnl: float
    realized_pnl_pct: float
    entry_fee: float = 0.0
    exit_fee: float = 0.0
    tds_deducted: float = 0.0
    net_realized_pnl: float = 0.0
    exchange_name: str = "Binance (USD)"
    exit_reason: str
    order_type: str = "MARKET"
    wholesale_entry_sniper: bool = False
    spread_savings_usd: float = 0.0
    accrued_funding_usd: float = 0.0
    funding_carry_apr: float = 0.0
    opened_at: float
    closed_at: float
    opened_at_iso: Optional[str] = None
    closed_at_iso: Optional[str] = None
    duration_seconds: Optional[float] = None
    execution_time_ms: Optional[float] = None
    opened_by: Optional[str] = "AutoTrader"
    agent_rationale: Optional[str] = None

class PaperAccountState(BaseModel):
    account_id: str
    quote_currency: str = "USDT"
    cash_balance: float
    total_equity: float
    unrealized_pnl: float
    realized_pnl: float
    margin_used: float
    margin_available: float
    total_fees_paid: float = 0.0
    total_tds_deducted: float = 0.0
    win_rate_pct: float
    total_trades_count: int
    open_positions: List[PaperPosition] = []
    trade_history: List[PaperTradeRecord] = []

class InitializePaperAccountRequest(BaseModel):
    initial_balance: float = 10000.0
    quote_currency: str = "USDT"
    default_allocation_pct: float = 5.0
    max_leverage: int = 20

    @field_validator("initial_balance")
    @classmethod
    def _v_bal(cls, v: float) -> float:
        return validate_finite_float(v, min_val=100.0, max_val=10_000_000.0)

    @field_validator("default_allocation_pct")
    @classmethod
    def _v_alloc(cls, v: float) -> float:
        return validate_finite_float(v, min_val=0.5, max_val=50.0)

    @field_validator("max_leverage")
    @classmethod
    def _v_max_lev(cls, v: int) -> int:
        if v < 1 or v > 50:
            raise ValueError("max_leverage must be between 1 and 50")
        return v

    @field_validator("quote_currency")
    @classmethod
    def _v_quote(cls, v: str) -> str:
        q = (v or "USDT").strip().upper()
        if q not in {"USDT", "USD", "USDC"}:
            raise ValueError("Unsupported quote_currency")
        return q

# 3. 5-Stage Multi-Agent AI Debate Schemas
class TechnicalPattern(BaseModel):
    name: str
    type: str
    timeframe: str
    reliability: float
    description: str

class SupportResistanceLevel(BaseModel):
    price: float
    type: str
    strength: str
    description: str

class NewsArticleSchema(BaseModel):
    source: str  # "CoinDesk" | "Cointelegraph" | "CryptoSlate"
    title: str
    link: str
    description: str
    published_at: str

class TimeframeScreenSchema(BaseModel):
    timeframe: str
    trend: str
    trend_description: str
    rsi_14: float
    rsi_condition: str
    ema_20: float
    ema_50: float
    ema_200: Optional[float] = None
    ema_alignment: str
    key_demand_zone: List[float]
    key_supply_zone: List[float]
    structure_signal: str
    volatility_atr: float
    fresh_ema_cross: str = "NONE"
    summary: str

class MultiTimeframeConfluenceSchema(BaseModel):
    symbol: str
    current_price: float
    screen_1d: TimeframeScreenSchema
    screen_4h: TimeframeScreenSchema
    screen_15m: TimeframeScreenSchema
    alignment_score: str
    confluence_direction: str
    confluence_confidence: float
    counter_trend_warning: bool
    recommended_action: str
    timestamp: float

# Stage 1: Google Gemini 3.7 Flash Vision & Multi-Timeframe Analyzer
class Stage1GeminiVisionResult(BaseModel):
    status: str = "completed"
    agent_name: str
    model: str
    latency_ms: int
    patterns: List[TechnicalPattern]
    key_levels: List[SupportResistanceLevel]
    rsi_status: Dict[str, Any]
    volume_analysis: str
    initial_thesis: Dict[str, Any]
    multi_timeframe_confluence: Optional[MultiTimeframeConfluenceSchema] = None

# Stage 2 (NEW): NVIDIA NIM Live News & Sentiment Ingestion (CoinDesk, Cointelegraph, CryptoSlate)
class Stage2NewsSentimentResult(BaseModel):
    status: str = "completed"
    agent_name: str
    model: str
    latency_ms: int
    sentiment_label: str  # "BULLISH" | "NEUTRAL" | "BEARISH"
    sentiment_score: float  # 0.0 to 100.0
    news_gist: str
    key_catalysts: List[str]
    macro_narrative: str
    articles: List[NewsArticleSchema]
    source_sentiment_breakdown: Dict[str, Any]

# Stage 3: NVIDIA DeepSeek Reasoning & Macro Order Flow Engine
class DeepSeekQuestionResult(BaseModel):
    type: str = "choice"  # "choice" | "score" | "noul"
    value: Any  # choice string, score string, or boolean
    probabilities: Dict[str, float] = {}
    confidence: float = 0.0
    instructions: Optional[str] = None

# Backward compatibility alias
JevQuestionResult = DeepSeekQuestionResult

class StageDeepSeekReasoningResult(BaseModel):
    status: str = "completed"
    agent_name: str = "NVIDIA DeepSeek (Reasoning & Macro Order Flow)"
    model: str = "deepseek-ai/deepseek-r1"
    latency_ms: int = 120
    execution_bias: DeepSeekQuestionResult
    market_regime: DeepSeekQuestionResult
    high_probability_edge: DeepSeekQuestionResult
    execution_urgency: DeepSeekQuestionResult
    toxic_flow_detected: DeepSeekQuestionResult
    fast_twitch_conviction: DeepSeekQuestionResult
    chain_of_thought: str = ""
    deepseek_reasoning: str = ""
    order_flow_imbalance: float = 0.0
    predatory_liquidation_risk: str = "LOW"
    raw_results: Dict[str, Any] = {}
    summary: str = ""

# Backward compatibility alias
StageJevSystemOneResult = StageDeepSeekReasoningResult

# ========================================================
# 🧠 Continuous AI Trade Learner & Playbook Schemas
# ========================================================
class AITradeAuditPostMortem(BaseModel):
    trade_id: str
    symbol: str
    side: str
    entry_price: float
    exit_price: float
    pnl_usd: float
    pnl_pct: float
    outcome: str  # "WIN" | "LOSS" | "BREAKEVEN"
    exit_reason: str
    root_cause_analysis: str
    cloud_ai_performance_verdict: str
    actionable_rule: str
    rule_category: str = "ENTRY_FILTER"  # "ENTRY_FILTER" | "STOP_MANAGEMENT" | "LIQUIDITY_TRAP" | "MTF_CONFLUENCE" | "MOMENTUM_RUNNER"
    confidence_adjustment: float = 0.0
    analyzed_by_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    timestamp: float = 0.0

class EvolvingTradingRule(BaseModel):
    rule_id: str
    rule_text: str
    rule_type: str = "AVOID_TRAP"  # "AVOID_TRAP" | "REPLICATE_EDGE" | "STOP_DISCIPLINE"
    target_asset: str = "ALL"
    win_rate_impact: str = "+5.2% Win Rate"
    sample_size: int = 1
    created_at: float = 0.0

class AIPlaybookSummary(BaseModel):
    total_trades_analyzed: int
    winning_rules_count: int
    failure_traps_count: int
    active_playbook_rules: List[EvolvingTradingRule]
    agent_accuracy_scorecard: Dict[str, float] = {}

class KellySizingSchema(BaseModel):
    recommended_position_usd: float
    kelly_fraction_pct: float
    raw_kelly_pct: float
    payoff_ratio_b: float
    win_probability: float
    expected_value: float
    max_loss_usd: float
    portfolio_heat_pct: float
    sizing_regime: str
    risk_multiplier: float
    trade_grade: Optional[str] = "A"
    trade_grade_badge: Optional[str] = None
    kappa_used: Optional[float] = 0.50
    formula_breakdown: str

# Stage 4: NVIDIA NIM Quantitative & Mathematical Stress Engine (Ingests Stage 1 + Stage 2 + Jev System 1)
class Stage3NvidiaNimResult(BaseModel):
    status: str = "completed"
    agent_name: str
    model: str
    latency_ms: int
    stress_test_score: float
    risk_reward_ratio: float
    atr_volatility: Dict[str, Any]
    monte_carlo_win_rate: float
    liquidity_depth_rating: str
    verdict: str
    adjustments_proposed: Optional[Dict[str, Any]] = None
    mathematical_proof: str
    kelly_sizing: Optional[KellySizingSchema] = None

# Stage 5: OpenAI Flagship Risk & Liquidity Trap Guard
class Stage4OpenAIRiskResult(BaseModel):
    status: str = "completed"
    agent_name: str
    model: str
    latency_ms: int
    liquidity_sweep_risk: str
    false_breakout_probability: float
    orderBlockStatus: Optional[str] = None
    order_block_status: str
    macro_trap_alert: Optional[str] = None
    playbook_veto_alert: Optional[str] = None
    critique_of_gemini: str
    critique_of_nvidia: str
    safety_score: float

class PlaybookVetoSchema(BaseModel):
    is_vetoed: bool = False
    rule_id: Optional[str] = None
    rule_type: Optional[str] = None
    rule_text: Optional[str] = None
    target_asset: Optional[str] = None
    veto_reason: Optional[str] = None
    confidence_penalty: float = 0.0
    actionable_directive: Optional[str] = None

# Stage 6: Gemini 3.7 Flash Consensus Arbiter (Reconciles System 1 & System 2)
class Stage5GeminiArbiterResult(BaseModel):
    status: str = "completed"
    agent_name: str
    model: str
    latency_ms: int
    consensus_signal: SignalAction
    consensus_confidence: float
    execution_plan: Dict[str, Any]
    executive_summary: str
    key_invalidation_condition: str
    agent_consensus_matrix: Dict[str, Any]
    playbook_veto: Optional[PlaybookVetoSchema] = None

class DebateMessageSchema(BaseModel):
    id: str
    stage_number: int
    stageNumber: Optional[int] = None
    agent_id: str
    agentId: Optional[str] = None
    agent_name: str
    agentName: Optional[str] = None
    agent_badge: str
    agentBadge: Optional[str] = None
    avatar_color: str
    avatarColor: Optional[str] = None
    model: str
    timestamp: str
    content: str
    highlight_pills: Optional[List[str]] = []
    highlightPills: Optional[List[str]] = []

class DerivativesMicrostructureSchema(BaseModel):
    symbol: str
    mark_price: float
    index_price: float
    basis_spread_pct: float
    funding_rate_8h_pct: float
    funding_regime: str  # "CROWDED_LONGS", "CROWDED_SHORTS", "NEUTRAL"
    open_interest_usd: float
    open_interest_change_1h_pct: float
    oi_interpretation: str
    taker_buy_ratio: float
    taker_buy_vol_usd: float
    taker_sell_vol_usd: float
    cvd_divergence: str
    predatory_liquidation_risk: str  # "HIGH", "MODERATE", "LOW"
    liquidation_bias: str
    liquidation_sweep_entry: Optional[float] = None
    recommended_order_type: str = "LIMIT"  # "LIMIT" or "MARKET"
    sweep_discount_pct: float = 0.0
    sweep_zone_low: Optional[float] = None
    sweep_zone_high: Optional[float] = None
    sniping_rationale: Optional[str] = None
    annualized_carry_apr: float = 0.0
    carry_regime: str = "NEUTRAL_CARRY"
    carry_cashflow_8h_usd: float = 0.0
    carry_rationale: Optional[str] = None
    summary: str
    timestamp: float = Field(default_factory=time.time)

class MacroCalendarStatusSchema(BaseModel):
    status: str                         # "CLEAR", "WATCH_ZONE", "LOCKOUT_ACTIVE", "POST_EVENT_COOLOFF"
    lockout_active: bool
    tighten_stops_required: bool
    active_event_name: Optional[str] = None
    active_event_impact: Optional[str] = None
    minutes_to_event: Optional[int] = None
    directive: str
    upcoming_events: List[Dict[str, Any]] = Field(default_factory=list)

class AnalyzeAndTradeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    timeframe: str = "1H"
    chart_image_base64: Optional[str] = Field(default=None, max_length=2_000_000)
    current_price: Optional[float] = None
    strategy_preset: Optional[str] = Field(default="Swing Trading", max_length=64)
    auto_execute: Optional[bool] = False
    custom_gemini_key: Optional[str] = Field(default=None, max_length=256)
    custom_nvidia_key: Optional[str] = Field(default=None, max_length=256)
    custom_openai_key: Optional[str] = Field(default=None, max_length=256)
    custom_deepseek_key: Optional[str] = Field(default=None, max_length=256)
    custom_typesafe_key: Optional[str] = Field(default=None, max_length=256)
    custom_jev_key: Optional[str] = Field(default=None, max_length=256)

    @field_validator("symbol")
    @classmethod
    def _v_analyze_sym(cls, v: str) -> str:
        return validate_clean_symbol(v)

    @field_validator("current_price")
    @classmethod
    def _v_analyze_price(cls, v: Optional[float]) -> Optional[float]:
        return validate_finite_float(v, min_val=1e-8, max_val=100_000_000.0)

    @field_validator("timeframe")
    @classmethod
    def _v_tf(cls, v: str) -> str:
        tf = (v or "1H").strip()
        if tf.lower() not in {"1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w"}:
            raise ValueError("Unsupported timeframe")
        return tf

class BTCGatekeeperStatusSchema(BaseModel):
    btc_price: float
    btc_1h_trend: str
    btc_trend_1h: Optional[str] = None
    btc_4h_trend: str
    btc_trend_4h: Optional[str] = None
    btc_ema_50_1h: float
    btc_rsi_14_1h: float
    altcoin_long_allowed: bool
    altcoin_short_allowed: bool
    gatekeeper_reason: str
    directive: str
    timestamp: float

    def __init__(self, **data):
        super().__init__(**data)
        if not self.btc_trend_1h:
            self.btc_trend_1h = self.btc_1h_trend
        if not self.btc_trend_4h:
            self.btc_trend_4h = self.btc_4h_trend

class RelativeStrengthSchema(BaseModel):
    symbol: str
    benchmark: str = "BTC"
    rs_score: float
    asset_change_24h: float
    benchmark_change_24h: float
    status: str  # "MOMENTUM_LEADER", "NEUTRAL", "LAGGARD_DRAG", "DEEP_UNDERPERFORMER", "BENCHMARK"
    long_conviction_modifier: float
    short_conviction_modifier: float
    is_long_vetoed: bool = False
    is_short_vetoed: bool = False
    directive: str
    timestamp: float = Field(default_factory=time.time)

class AnalyzeAndTradeResponse(BaseModel):
    symbol: str
    timeframe: str
    current_price: float
    analyzed_at: str
    stage1: Stage1GeminiVisionResult
    stage2: Stage2NewsSentimentResult
    stage_deepseek: Optional[StageDeepSeekReasoningResult] = None
    stage_jev: Optional[StageJevSystemOneResult] = None  # Backward compatibility
    stage3: Stage3NvidiaNimResult
    stage4: Stage4OpenAIRiskResult
    stage5: Stage5GeminiArbiterResult
    derivatives_data: Optional[DerivativesMicrostructureSchema] = None
    macro_status: Optional[MacroCalendarStatusSchema] = None
    btc_gatekeeper: Optional[BTCGatekeeperStatusSchema] = None
    relative_strength: Optional[RelativeStrengthSchema] = None
    playbook_veto: Optional[PlaybookVetoSchema] = None
    debate_stream: List[DebateMessageSchema]
    auto_executed: bool
    executed_position: Optional[PaperPosition] = None
