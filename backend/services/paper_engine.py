import time
import math
import uuid
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any
from backend.models.schemas import (
    PaperAccountState,
    PaperPosition,
    PaperTradeRecord,
    PlacePaperOrderRequest,
    PositionSide,
    OrderStatus,
    OrderType,
    validate_clean_symbol,
)

from backend.services.fee_service import fee_service, ExchangeFeePreset

is_serverless = os.environ.get("VERCEL") == "1" or os.environ.get("AWS_LAMBDA_FUNCTION_NAME") is not None
if is_serverless:
    DATA_DIR = Path("/tmp/data")
else:
    DATA_DIR = Path(__file__).resolve().parent.parent / "data"

try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    DATA_DIR = Path("/tmp/data")
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

STORAGE_FILE = DATA_DIR / "paper_account.json"

class VirtualPaperEngine:
    def __init__(
        self,
        account_id: str = "default_paper_account",
        initial_balance: float = 10000.0,
        quote_currency: str = "USDT",
        default_allocation_pct: float = 5.0,
        max_leverage: int = 20,
        max_concurrent_positions: int = 5,
        storage_file: Optional[Path] = None,
    ):
        self.account_id = account_id
        self.quote_currency = quote_currency
        self.starting_capital = initial_balance
        self.cash_balance = initial_balance
        self.default_allocation_pct = default_allocation_pct
        self.max_leverage = max_leverage
        self.max_concurrent_positions = max_concurrent_positions
        self.storage_file = storage_file or STORAGE_FILE
        
        self.open_positions: Dict[str, PaperPosition] = {}
        self.trade_history: List[PaperTradeRecord] = []
        
        self.winning_trades: int = 0
        self.losing_trades: int = 0
        self.total_fees_paid: float = 0.0
        self.total_tds_deducted: float = 0.0
        
        # Load persisted trades from disk
        self._load_from_disk()

    def _save_to_disk(self):
        try:
            data = {
                "account_id": self.account_id,
                "quote_currency": self.quote_currency,
                "starting_capital": self.starting_capital,
                "cash_balance": self.cash_balance,
                "winning_trades": self.winning_trades,
                "losing_trades": self.losing_trades,
                "total_fees_paid": self.total_fees_paid,
                "total_tds_deducted": self.total_tds_deducted,
                "open_positions": [p.dict() for p in self.open_positions.values()],
                "trade_history": [t.dict() for t in self.trade_history],
            }
            with open(self.storage_file, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"[PaperEngine] Save error: {e}")

    def _load_from_disk(self):
        if self.storage_file.exists():
            try:
                with open(self.storage_file, "r") as f:
                    data = json.load(f)
                    raw_start = data.get("starting_capital", 10000.0)
                    if isinstance(raw_start, (int, float)) and math.isfinite(raw_start) and raw_start > 0:
                        self.starting_capital = float(raw_start)
                    raw_cash = data.get("cash_balance", self.starting_capital)
                    self.cash_balance = float(raw_cash) if isinstance(raw_cash, (int, float)) and math.isfinite(raw_cash) else self.starting_capital
                    self.winning_trades = data.get("winning_trades", 0)
                    self.losing_trades = data.get("losing_trades", 0)
                    raw_fees = data.get("total_fees_paid", 0.0)
                    self.total_fees_paid = float(raw_fees) if isinstance(raw_fees, (int, float)) and math.isfinite(raw_fees) else 0.0
                    raw_tds = data.get("total_tds_deducted", 0.0)
                    self.total_tds_deducted = float(raw_tds) if isinstance(raw_tds, (int, float)) and math.isfinite(raw_tds) else 0.0
                    
                    self.open_positions = {}
                    for p in data.get("open_positions", []):
                        sym_str = str(p.get("symbol", ""))
                        if "://" in sym_str or len(sym_str) > 24:
                            continue
                        pos = PaperPosition(**p)
                        self.open_positions[pos.position_id] = pos
                        
                    self.trade_history = [
                        PaperTradeRecord(**t) for t in data.get("trade_history", [])
                    ]
                    print(f"[PaperEngine] Loaded {len(self.open_positions)} open positions & {len(self.trade_history)} trade records from {self.storage_file}")
            except Exception as e:
                print(f"[PaperEngine] Load error: {e}")

    def initialize(
        self,
        initial_balance: float = 10000.0,
        quote_currency: str = "USDT",
        default_allocation_pct: float = 5.0,
        max_leverage: int = 20,
    ) -> PaperAccountState:
        if not math.isfinite(initial_balance) or initial_balance < 100.0 or initial_balance > 10_000_000.0:
            raise ValueError("initial_balance must be finite and between 100 and 10,000,000")
        self.starting_capital = float(initial_balance)
        self.cash_balance = float(initial_balance)
        self.quote_currency = quote_currency
        self.default_allocation_pct = default_allocation_pct
        self.max_leverage = max_leverage
        self.open_positions.clear()
        self.trade_history.clear()
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_fees_paid = 0.0
        self.total_tds_deducted = 0.0
        self._save_to_disk()
        return self.get_state()

    def get_state(self, current_prices: Optional[Dict[str, float]] = None, limit: Optional[int] = None) -> PaperAccountState:
        # Fetch real-time live price map from symbol_resolver
        from backend.services.symbol_resolver import symbol_resolver
        try:
            symbol_resolver.refresh_live_binance_prices()
            price_map = {item["symbol"]: item["base_price"] for item in symbol_resolver.pairs_db}
            price_map.update({f"{item['symbol']}/USDT": item["base_price"] for item in symbol_resolver.pairs_db})
            if current_prices:
                for k, v in current_prices.items():
                    price_map[k] = v
                    if "/" in k:
                        clean = k.split("/")[0].upper()
                        price_map[clean] = v
                        price_map[f"{clean}USDT"] = v
                    else:
                        clean = k.upper()
                        price_map[f"{clean}/USDT"] = v
                        price_map[f"{clean}USDT"] = v
            self.evaluate_price_ticks(price_map)
        except Exception as e:
            if current_prices:
                fallback_map = dict(current_prices)
                for k, v in current_prices.items():
                    if "/" in k:
                        clean = k.split("/")[0].upper()
                        fallback_map[clean] = v
                        fallback_map[f"{clean}USDT"] = v
                    else:
                        clean = k.upper()
                        fallback_map[f"{clean}/USDT"] = v
                        fallback_map[f"{clean}USDT"] = v
                self.evaluate_price_ticks(fallback_map)

        if not math.isfinite(self.cash_balance):
            self.cash_balance = self.starting_capital if math.isfinite(self.starting_capital) else 10000.0
        unrealized_pnl = sum(p.unrealized_pnl for p in self.open_positions.values() if math.isfinite(p.unrealized_pnl))
        margin_used = sum(p.margin_used for p in self.open_positions.values() if math.isfinite(p.margin_used))
        total_equity = self.cash_balance + margin_used + unrealized_pnl
        margin_available = max(0.0, self.cash_balance)
        realized_pnl = sum(
            t.net_realized_pnl if (t.net_realized_pnl != 0.0 or t.realized_pnl == 0.0) else (t.realized_pnl - t.entry_fee - t.exit_fee)
            for t in self.trade_history
        )
        
        total_closed = len(self.trade_history)
        win_rate = (self.winning_trades / total_closed * 100.0) if total_closed > 0 else 0.0

        return PaperAccountState(
            account_id=self.account_id,
            quote_currency=self.quote_currency,
            cash_balance=round(self.cash_balance, 2),
            total_equity=round(total_equity, 2),
            unrealized_pnl=round(unrealized_pnl, 2),
            realized_pnl=round(realized_pnl, 2),
            margin_used=round(margin_used, 2),
            margin_available=round(margin_available, 2),
            total_fees_paid=round(self.total_fees_paid, 2),
            total_tds_deducted=round(self.total_tds_deducted, 2),
            win_rate_pct=round(win_rate, 1),
            total_trades_count=total_closed,
            open_positions=list(self.open_positions.values()),
            trade_history=self.trade_history if (limit is None or limit <= 0) else self.trade_history[-limit:],
        )

    @property
    def total_equity(self) -> float:
        margin_used = sum(p.margin_used for p in self.open_positions.values())
        unrealized_pnl = sum(p.unrealized_pnl for p in self.open_positions.values())
        return round(self.cash_balance + margin_used + unrealized_pnl, 2)

    def get_dynamic_max_positions(self) -> int:
        """
        Dynamically scale concurrent open positions capacity based on available capital/equity:
        - <= $2,500: 3 positions (focused capital risk)
        - <= $6,000: 5 positions
        - <= $15,000: 8 positions
        - <= $30,000: 10 positions
        - > $30,000: 15 positions
        """
        eq = self.total_equity or self.cash_balance or 10000.0
        if eq <= 2500.0:
            slots = 3
        elif eq <= 6000.0:
            slots = 5
        elif eq <= 15000.0:
            slots = 8
        elif eq <= 30000.0:
            slots = 10
        else:
            slots = 15
        return max(self.max_concurrent_positions, slots)

    def execute_order(
        self,
        order: PlacePaperOrderRequest,
        current_market_price: float,
    ) -> PaperPosition:
        # 1. Protection Guard: Max 1 position per asset (prevent over-stacking / duplicate entries)
        for existing_id, existing_pos in self.open_positions.items():
            if existing_pos.symbol.upper() == order.symbol.upper():
                print(f"[PaperEngine Guard] Position in {order.symbol} already exists ({existing_id}). Preventing duplicate stacking.")
                return existing_pos

        # 2. Protection Guard: Max concurrent positions limit across portfolio dynamically scaled to capital
        effective_max = self.get_dynamic_max_positions()
        if len(self.open_positions) >= effective_max:
            print(f"[PaperEngine Guard] Max concurrent positions limit ({effective_max} slots based on ${self.total_equity:,.2f} equity) reached. Skipping order on {order.symbol}.")
            # Return first existing position as fallback
            return list(self.open_positions.values())[0]

        leverage = min(max(1, order.leverage), self.max_leverage)
        entry_price = order.entry_price or current_market_price
        
        is_wholesale_sniper = False
        spread_savings_usd = 0.0

        # Phase 3: Wholesale Limit Sniping Engine (with strict directional validity guard)
        if getattr(order, "order_type", "MARKET") == "LIMIT" and getattr(order, "wholesale_limit_price", None):
            limit_p = float(order.wholesale_limit_price)
            is_valid_limit = (
                (order.side == PositionSide.LONG and 0 < limit_p <= current_market_price) or
                (order.side == PositionSide.SHORT and limit_p >= current_market_price)
            )
            if is_valid_limit:
                entry_price = limit_p
                is_wholesale_sniper = True
                spread_diff = (current_market_price - entry_price) if order.side == PositionSide.LONG else (entry_price - current_market_price)
                spread_savings_usd = round(max(0.0, spread_diff) * (order.size_usd / entry_price), 2)
                print(f"[PaperEngine Sniper] 🎯 WHOLESALE LIMIT SNIPER FILLED: {order.symbol} @ ${entry_price:,.4f} (Saved ${spread_savings_usd:,.2f} vs retail market chase @ ${current_market_price:,.4f})")
            else:
                entry_price = current_market_price
                print(f"[PaperEngine Guard] Ignored non-favorable {order.side.value} limit ${limit_p:,.4f} vs market ${current_market_price:,.4f}; filled at market.")
        
        size_usd = order.size_usd
        margin_required = size_usd / leverage
        
        # Determine exchange fee preset based on quote currency
        fee_preset = fee_service.determine_preset(self.quote_currency)
        is_maker_entry = is_wholesale_sniper or (getattr(order, "order_type", "MARKET") == "LIMIT")
        entry_fee_info = fee_service.calculate_entry_fee(size_usd, fee_preset, is_maker=is_maker_entry)
        entry_fee = entry_fee_info["total_entry_fee_usd"]

        total_cash_needed = margin_required + entry_fee
        if total_cash_needed > self.cash_balance:
            margin_required = max(10.0, (self.cash_balance - entry_fee) * 0.95)
            size_usd = margin_required * leverage
            entry_fee_info = fee_service.calculate_entry_fee(size_usd, fee_preset, is_maker=is_maker_entry)
            entry_fee = entry_fee_info["total_entry_fee_usd"]

        self.cash_balance -= (margin_required + entry_fee)
        self.total_fees_paid += entry_fee
        quantity = size_usd / entry_price
        
        if order.side == PositionSide.LONG:
            liquidation_price = entry_price * (1.0 - (0.9 / leverage))
        else:
            liquidation_price = entry_price * (1.0 + (0.9 / leverage))

        pos_id = f"pos_{uuid.uuid4().hex[:8]}"
        opened_ts = time.time()
        import datetime
        opened_iso = datetime.datetime.fromtimestamp(
            opened_ts,
            tz=datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        ).strftime("%Y-%m-%d %I:%M:%S %p IST")

        position = PaperPosition(
            position_id=pos_id,
            symbol=order.symbol,
            side=order.side,
            entry_price=round(entry_price, 4 if entry_price < 1 else 2),
            current_price=round(entry_price, 4 if entry_price < 1 else 2),
            size_usd=round(size_usd, 2),
            quantity=round(quantity, 6),
            leverage=leverage,
            margin_used=round(margin_required, 2),
            liquidation_price=round(liquidation_price, 4 if liquidation_price < 1 else 2),
            take_profit_1=order.take_profit_1,
            take_profit_2=order.take_profit_2,
            stop_loss=order.stop_loss,
            highest_price_seen=round(entry_price, 4 if entry_price < 1 else 2),
            lowest_price_seen=round(entry_price, 4 if entry_price < 1 else 2),
            trailing_stop_active=False,
            chandelier_atr=order.chandelier_atr,
            chandelier_multiplier=order.chandelier_multiplier or 2.8,
            entry_adx=getattr(order, "entry_adx", None),
            order_type=getattr(order, "order_type", "MARKET"),
            wholesale_entry_sniper=is_wholesale_sniper,
            spread_savings_usd=spread_savings_usd,
            unrealized_pnl=0.0,
            unrealized_pnl_pct=0.0,
            entry_fee_paid=round(entry_fee, 4),
            exchange_model=entry_fee_info["exchange"],
            opened_at=opened_ts,
            opened_at_iso=opened_iso,
            execution_time_ms=order.execution_time_ms,
            opened_by=order.opened_by or "AutoTrader",
            status=OrderStatus.OPEN,
        )

        self.open_positions[pos_id] = position
        self._save_to_disk()
        return position

    @staticmethod
    def calculate_adaptive_tp1_partial_scale(pos: PaperPosition) -> Dict[str, Any]:
        """
        Research-grounded Quantitative Partial Take-Profit Scaling Formula:
        Balances Sharpe/variance reduction in volatile chop vs right-tail runner capture in trends.
        Formula:
            f1 = clip(0.35 + 0.10*max(0, atr_pct - 1.8) - 0.14*clip((adx - 18)/25, 0, 1) - 0.04*max(0, (R2/R1) - 3.0), 0.20, 0.50)
        """
        ep = float(pos.entry_price or 1.0)
        atr_pct = ((float(pos.chandelier_atr) / ep) * 100.0) if (pos.chandelier_atr and ep > 0) else 1.8
        adx_val = float(pos.entry_adx) if pos.entry_adx is not None else 25.0

        sl_dist = abs(ep - float(pos.stop_loss)) if (pos.stop_loss and abs(ep - float(pos.stop_loss)) > 0) else (ep * 0.018)
        tp1_dist = abs(float(pos.take_profit_1) - ep) if pos.take_profit_1 else (sl_dist * 1.50)
        tp2_dist = abs(float(pos.take_profit_2) - ep) if pos.take_profit_2 else (sl_dist * 5.50)
        rr1 = tp1_dist / max(1e-8, sl_dist)
        rr2 = tp2_dist / max(1e-8, sl_dist)
        tail_ratio = (rr2 / rr1) if rr1 > 0 else 3.0

        vol_adj = 0.10 * max(0.0, atr_pct - 1.8)
        trend_adj = 0.14 * min(1.0, max(0.0, (adx_val - 18.0) / 25.0))
        tail_adj = 0.04 * max(0.0, tail_ratio - 3.0)
        raw_ratio = 0.35 + vol_adj - trend_adj - tail_adj
        partial_ratio = round(min(0.50, max(0.20, raw_ratio)), 2)
        return {
            "partial_ratio": partial_ratio,
            "remaining_ratio": round(1.0 - partial_ratio, 2),
            "atr_pct": round(atr_pct, 2),
            "adx": round(adx_val, 1),
            "tail_ratio": round(tail_ratio, 2),
        }

    def close_position_manually(self, position_id: str, exit_price: float) -> Optional[PaperTradeRecord]:
        if position_id in self.open_positions:
            pos = self.open_positions.pop(position_id)
            record = self._close_position(pos, exit_price, "MANUAL_CLOSE")
            self._save_to_disk()
            return record
        return None

    def evaluate_price_ticks(self, price_map: Dict[str, float]) -> List[PaperTradeRecord]:
        closed_trades: List[PaperTradeRecord] = []
        positions_to_remove = []

        for pos_id, pos in self.open_positions.items():
            sym_key = pos.symbol.split("/")[0].upper()
            current_price = price_map.get(pos.symbol) or price_map.get(sym_key)
            if not current_price:
                continue

            pos.current_price = current_price

            # Update High-Water and Low-Water Marks for Adaptive Chandelier Trailing
            if pos.side == PositionSide.LONG:
                pos.highest_price_seen = max(pos.highest_price_seen or current_price, current_price)
                price_delta_pct = (current_price - pos.entry_price) / pos.entry_price
            else:
                pos.lowest_price_seen = min(pos.lowest_price_seen or current_price, current_price)
                price_delta_pct = (pos.entry_price - current_price) / pos.entry_price

            pos.unrealized_pnl_pct = round(price_delta_pct * pos.leverage * 100.0, 2)
            pos.unrealized_pnl = round(pos.margin_used * (pos.unrealized_pnl_pct / 100.0), 2)

            # ==============================================================
            # 🚀 2Y NUMBA-VALIDATED ADAPTIVE FORMULA TP1 SCALE-OUT & RUNNER ENGINE
            # ==============================================================
            if pos.take_profit_1:
                tp1_hit = (pos.side == PositionSide.LONG and current_price >= pos.take_profit_1) or \
                          (pos.side == PositionSide.SHORT and current_price <= pos.take_profit_1)
                if tp1_hit:
                    # 1. Compute optimal adaptive partial close % from ATR volatility, ADX trend strength, and TP2/TP1 R-ratio
                    scale_meta = self.calculate_adaptive_tp1_partial_scale(pos)
                    partial_ratio = scale_meta["partial_ratio"]
                    remaining_ratio = scale_meta["remaining_ratio"]
                    pct_int = int(round(partial_ratio * 100))
                    rem_int = int(round(remaining_ratio * 100))
                    scaled_margin = pos.margin_used * partial_ratio
                    scaled_notional = pos.size_usd * partial_ratio
                    if pos.side == PositionSide.LONG:
                        scaled_pnl_pct = (pos.take_profit_1 - pos.entry_price) / pos.entry_price * pos.leverage
                    else:
                        scaled_pnl_pct = (pos.entry_price - pos.take_profit_1) / pos.entry_price * pos.leverage
                    
                    gross_pnl = scaled_margin * scaled_pnl_pct
                    
                    # Fee Calculation for partial exit (Resting Take-Profit Limit order gets Maker execution)
                    fee_preset = fee_service.determine_preset(self.quote_currency)
                    exit_fee_info = fee_service.calculate_exit_fee_and_tax(scaled_notional, fee_preset, is_closing_trade=True, is_maker=True)
                    exit_fee = exit_fee_info["trading_fee_usd"]
                    tds_fee = exit_fee_info["tds_usd"]
                    total_exit_deduction = exit_fee_info["total_exit_deduction_usd"]

                    self.total_fees_paid += exit_fee
                    self.total_tds_deducted += tds_fee

                    scaled_entry_fee = pos.entry_fee_paid * partial_ratio
                    net_pnl = gross_pnl - scaled_entry_fee - total_exit_deduction
                    
                    self.cash_balance += max(0.0, scaled_margin + gross_pnl - total_exit_deduction)
                    if net_pnl > 0:
                        self.winning_trades += 1
                    else:
                        self.losing_trades += 1

                    scale_record = PaperTradeRecord(
                        trade_id=f"tr_tp1_{uuid.uuid4().hex[:6]}",
                        symbol=pos.symbol,
                        side=pos.side,
                        entry_price=pos.entry_price,
                        exit_price=pos.take_profit_1,
                        take_profit_1=pos.take_profit_1,
                        take_profit_2=pos.take_profit_2,
                        stop_loss=pos.stop_loss,
                        size_usd=round(scaled_notional, 2),
                        leverage=pos.leverage,
                        realized_pnl=round(gross_pnl, 2),
                        realized_pnl_pct=round(scaled_pnl_pct * 100.0, 2),
                        entry_fee=round(scaled_entry_fee, 4),
                        exit_fee=round(exit_fee, 4),
                        tds_deducted=round(tds_fee, 4),
                        net_realized_pnl=round(net_pnl, 2),
                        exchange_name=exit_fee_info["exchange"],
                        exit_reason=f"TP1_SCALE_OUT_{pct_int}%",
                        opened_at=pos.opened_at,
                        closed_at=time.time(),
                        agent_rationale=(
                            f"Adaptive Formula TP1: closed {pct_int}% @ {pos.take_profit_1} "
                            f"(ATR={scale_meta['atr_pct']}%, ADX={scale_meta['adx']}, TailR={scale_meta['tail_ratio']}x). "
                            f"Fee: ${exit_fee:,.2f}. Remaining {rem_int}% runner trailed via Chandelier ATR."
                        ),
                    )
                    self.trade_history.append(scale_record)
                    closed_trades.append(scale_record)

                    # 2. Adjust remaining runner position
                    pos.size_usd = round(pos.size_usd * remaining_ratio, 2)
                    pos.quantity = round(pos.quantity * remaining_ratio, 6)
                    pos.margin_used = round(pos.margin_used * remaining_ratio, 2)
                    pos.entry_fee_paid = round(pos.entry_fee_paid * remaining_ratio, 4)
                    tp1_target_executed = pos.take_profit_1
                    pos.tp1_hit_price = tp1_target_executed
                    pos.take_profit_1 = None  # TP1 cleared, runner now tracks Chandelier trailing
                    pos.trailing_stop_active = True

                    # 3. Lock Stop Loss with Buffered Profit Cushion (Phase 1)
                    # Secures 25% of the distance to TP1 above entry (or below entry for Short),
                    # protecting runner net profit while avoiding premature shakeouts on normal retests.
                    gain_tp1 = abs(tp1_target_executed - pos.entry_price)
                    buffered_gain = gain_tp1 * 0.25
                    prec = 4 if current_price < 1 else 2
                    if pos.side == PositionSide.LONG:
                        pos.stop_loss = round(pos.entry_price + buffered_gain, prec)
                    else:
                        pos.stop_loss = round(pos.entry_price - buffered_gain, prec)

            # ==============================================================
            # 🛡️ ADAPTIVE CHANDELIER ATR TRAILING STOP ENGINE (PHASE 1)
            # ==============================================================
            # ATR estimation: use assigned ATR from Stage 1 or dynamic candle proxy
            atr_val = pos.chandelier_atr or max(current_price * 0.018, abs(current_price - pos.entry_price) * 0.25)
            multiplier = pos.chandelier_multiplier or 2.8
            is_runner = (pos.take_profit_1 is None) or pos.trailing_stop_active

            # Adaptive Chandelier Exit logic for active runners
            if is_runner:
                pos.trailing_stop_active = True
                prec = 4 if current_price < 1 else 2
                if pos.side == PositionSide.LONG:
                    # Long Chandelier Exit = Highest Price Seen - (Multiplier * ATR)
                    high_water = pos.highest_price_seen or current_price
                    chandelier_exit = round(high_water - (atr_val * multiplier), prec)
                    # Runner floor: if TP1 was already taken, floor is buffered profit lock (35% of TP1 distance);
                    # Otherwise, floor is entry break-even (1.001)
                    if pos.tp1_hit_price:
                        gain_tp1 = abs(pos.tp1_hit_price - pos.entry_price)
                        be_floor = round(pos.entry_price + (gain_tp1 * 0.25), prec)
                    else:
                        be_floor = round(pos.entry_price * 1.001, prec)
                    target_stop = max(chandelier_exit, be_floor)
                    if pos.stop_loss:
                        pos.stop_loss = max(pos.stop_loss, target_stop)
                    else:
                        pos.stop_loss = target_stop

                elif pos.side == PositionSide.SHORT:
                    # Short Chandelier Exit = Lowest Price Seen + (Multiplier * ATR)
                    low_water = pos.lowest_price_seen or current_price
                    chandelier_exit = round(low_water + (atr_val * multiplier), prec)
                    # Runner ceiling: if TP1 was already taken, ceiling is buffered profit lock (35% of TP1 distance);
                    # Otherwise, ceiling is entry break-even (0.999)
                    if pos.tp1_hit_price:
                        gain_tp1 = abs(pos.tp1_hit_price - pos.entry_price)
                        be_ceiling = round(pos.entry_price - (gain_tp1 * 0.25), prec)
                    else:
                        be_ceiling = round(pos.entry_price * 0.999, prec)
                    target_stop = min(chandelier_exit, be_ceiling)
                    if pos.stop_loss:
                        pos.stop_loss = min(pos.stop_loss, target_stop)
                    else:
                        pos.stop_loss = target_stop

            # Check Liquidation
            if (pos.side == PositionSide.LONG and current_price <= pos.liquidation_price) or \
               (pos.side == PositionSide.SHORT and current_price >= pos.liquidation_price):
                trade_record = self._close_position(pos, pos.liquidation_price, "LIQUIDATION")
                closed_trades.append(trade_record)
                positions_to_remove.append(pos_id)
                continue

            # Check Stop-Loss / Chandelier Trailing Stop Trigger
            if pos.stop_loss:
                if (pos.side == PositionSide.LONG and current_price <= pos.stop_loss) or \
                   (pos.side == PositionSide.SHORT and current_price >= pos.stop_loss):
                    is_in_profit = (pos.side == PositionSide.LONG and pos.stop_loss > pos.entry_price * 1.002) or \
                                   (pos.side == PositionSide.SHORT and pos.stop_loss < pos.entry_price * 0.998)
                    is_be = (pos.side == PositionSide.LONG and pos.stop_loss >= pos.entry_price) or \
                            (pos.side == PositionSide.SHORT and pos.stop_loss <= pos.entry_price)
                    if is_in_profit and (pos.trailing_stop_active or is_runner):
                        exit_reason = "CHANDELIER_TRAILING_STOP_HIT"
                    elif is_be:
                        exit_reason = "BREAKEVEN_OR_TRAILING_STOP_HIT"
                    else:
                        exit_reason = "STOP_LOSS_TRIGGERED"
                    trade_record = self._close_position(pos, pos.stop_loss, exit_reason)
                    closed_trades.append(trade_record)
                    positions_to_remove.append(pos_id)
                    continue

            # Check Take-Profit 2 Milestone (Parabolic Extension or Full Exit)
            if pos.take_profit_2:
                tp2_hit = (pos.side == PositionSide.LONG and current_price >= pos.take_profit_2) or \
                          (pos.side == PositionSide.SHORT and current_price <= pos.take_profit_2)
                if tp2_hit:
                    # Parabolic expansion detected: tighten chandelier trailing stop to secure >=85% of TP2 gain,
                    # and tighten multiplier to 1.5x ATR to let the explosive mega-trend run!
                    if pos.side == PositionSide.LONG:
                        locked_floor = round(pos.take_profit_2 * 0.985, 4 if current_price < 1 else 2)
                        pos.stop_loss = max(pos.stop_loss or locked_floor, locked_floor)
                        pos.chandelier_multiplier = 1.5
                        pos.take_profit_2 = round(pos.take_profit_2 * 1.15, 4 if current_price < 1 else 2)
                    else:
                        locked_ceiling = round(pos.take_profit_2 * 1.015, 4 if current_price < 1 else 2)
                        pos.stop_loss = min(pos.stop_loss or locked_ceiling, locked_ceiling)
                        pos.chandelier_multiplier = 1.5
                        pos.take_profit_2 = round(pos.take_profit_2 * 0.85, 4 if current_price < 1 else 2)

        for pid in positions_to_remove:
            if pid in self.open_positions:
                del self.open_positions[pid]

        if positions_to_remove or closed_trades:
            self._save_to_disk()

        return closed_trades

    def _close_position(self, pos: PaperPosition, exit_price: float, reason: str) -> PaperTradeRecord:
        if pos.side == PositionSide.LONG:
            pnl_pct = (exit_price - pos.entry_price) / pos.entry_price * pos.leverage
        else:
            pnl_pct = (pos.entry_price - exit_price) / pos.entry_price * pos.leverage

        gross_realized_pnl = pos.margin_used * pnl_pct
        
        # Real fee & TDS calculation (Resting TP limit orders get Maker discount; SL/Chandelier market hits get Taker)
        fee_preset = fee_service.determine_preset(self.quote_currency)
        is_limit_exit = "TAKE_PROFIT" in str(reason).upper() or "LIMIT" in str(reason).upper()
        exit_fee_info = fee_service.calculate_exit_fee_and_tax(pos.size_usd, fee_preset, is_closing_trade=True, is_maker=is_limit_exit)
        exit_fee = exit_fee_info["trading_fee_usd"]
        tds_fee = exit_fee_info["tds_usd"]
        total_exit_deduction = exit_fee_info["total_exit_deduction_usd"]

        self.total_fees_paid += exit_fee
        self.total_tds_deducted += tds_fee

        funding_accrued = getattr(pos, "accrued_funding_usd", 0.0)
        net_realized_pnl = gross_realized_pnl - pos.entry_fee_paid - total_exit_deduction + funding_accrued
        returned_cash = max(0.0, pos.margin_used + gross_realized_pnl - total_exit_deduction + funding_accrued)
        self.cash_balance += returned_cash

        if net_realized_pnl > 0:
            self.winning_trades += 1
        else:
            self.losing_trades += 1

        closed_ts = time.time()
        import datetime
        closed_iso = datetime.datetime.fromtimestamp(
            closed_ts,
            tz=datetime.timezone(datetime.timedelta(hours=5, minutes=30))
        ).strftime("%Y-%m-%d %I:%M:%S %p IST")
        duration_sec = round(max(0.0, closed_ts - pos.opened_at), 1)

        record = PaperTradeRecord(
            trade_id=f"tr_{uuid.uuid4().hex[:8]}",
            symbol=pos.symbol,
            side=pos.side,
            entry_price=pos.entry_price,
            exit_price=round(exit_price, 4 if exit_price < 1 else 2),
            take_profit_1=pos.take_profit_1 or pos.tp1_hit_price,
            take_profit_2=pos.take_profit_2,
            stop_loss=pos.stop_loss,
            size_usd=pos.size_usd,
            leverage=pos.leverage,
            realized_pnl=round(gross_realized_pnl, 2),
            realized_pnl_pct=round(pnl_pct * 100.0, 2),
            entry_fee=round(pos.entry_fee_paid, 4),
            exit_fee=round(exit_fee, 4),
            tds_deducted=round(tds_fee, 4),
            net_realized_pnl=round(net_realized_pnl, 2),
            exchange_name=exit_fee_info["exchange"],
            exit_reason=reason,
            order_type=getattr(pos, "order_type", "MARKET"),
            wholesale_entry_sniper=getattr(pos, "wholesale_entry_sniper", False),
            spread_savings_usd=getattr(pos, "spread_savings_usd", 0.0),
            accrued_funding_usd=round(funding_accrued, 4),
            funding_carry_apr=round(getattr(pos, "funding_carry_apr", 0.0), 2),
            opened_at=pos.opened_at,
            closed_at=closed_ts,
            opened_at_iso=getattr(pos, "opened_at_iso", None),
            closed_at_iso=closed_iso,
            duration_seconds=duration_sec,
            execution_time_ms=getattr(pos, "execution_time_ms", None),
            opened_by=getattr(pos, "opened_by", "AutoTrader"),
        )

        self.trade_history.append(record)

        # 🧠 Record Post-Mortem in Self-Learning Adaptive Memory
        try:
            from backend.services.learning_memory import learning_memory_service
            learning_memory_service.record_closed_trade(
                symbol=pos.symbol,
                side=pos.side.value,
                entry_price=pos.entry_price,
                exit_price=exit_price,
                pnl_usd=net_realized_pnl,
                pnl_pct=pnl_pct * 100.0,
                exit_reason=reason,
                duration_seconds=duration_sec,
                agent_rationale=getattr(pos, "agent_rationale", f"Position opened at ${pos.entry_price:,.2f} exited via {reason}. Net PnL (after fees & TDS): ${net_realized_pnl:,.2f}."),
            )
        except Exception as e:
            print(f"[PaperEngine] Learning memory record notice: {e}")

        return record

    def apply_funding_rate_payment(self, symbol: str, funding_rate_8h_pct: float) -> Dict[str, Any]:
        """
        Phase 4: Funding Cash Flow Accrual Engine.
        Simulates / applies the 8-hour funding rate exchange settlement across matching open positions:
        - For LONGs: If funding > 0, long pays short (funding_usd < 0). If funding < 0, short pays long (funding_usd > 0).
        - For SHORTs: If funding > 0, long pays short (funding_usd > 0). If funding < 0, short pays long (funding_usd < 0).
        """
        settled_positions = []
        for pos_id, pos in self.open_positions.items():
            if pos.symbol.upper() == symbol.upper() or pos.symbol.split("/")[0].upper() == symbol.split("/")[0].upper():
                is_long = pos.side == PositionSide.LONG
                effective_rate = -funding_rate_8h_pct if is_long else funding_rate_8h_pct
                payment_usd = round(pos.size_usd * (effective_rate / 100.0), 4)
                pos.accrued_funding_usd = round(pos.accrued_funding_usd + payment_usd, 4)
                pos.funding_carry_apr = round(effective_rate * 3 * 365, 2)
                settled_positions.append({
                    "position_id": pos_id,
                    "symbol": pos.symbol,
                    "side": pos.side.value,
                    "payment_usd": payment_usd,
                    "total_accrued_funding_usd": pos.accrued_funding_usd,
                    "funding_carry_apr": pos.funding_carry_apr,
                })
        if settled_positions:
            self._save_to_disk()
            print(f"[PaperEngine Funding] Accrued 8h funding payment for {len(settled_positions)} {symbol} positions: Net={sum(p['payment_usd'] for p in settled_positions):+,.2f} USD")
        return {"settled_count": len(settled_positions), "positions": settled_positions}

paper_engine = VirtualPaperEngine()
