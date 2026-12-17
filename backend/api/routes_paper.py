from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from backend.models.schemas import (
    InitializePaperAccountRequest,
    PlacePaperOrderRequest,
    PaperAccountState,
    PaperPosition,
    validate_finite_float,
)
from backend.services.auth_service import require_admin, require_authenticated_user
from backend.services.paper_engine import paper_engine
from backend.services.symbol_resolver import symbol_resolver

router = APIRouter(prefix="/api/paper-trading", tags=["Paper Trading Engine"])


class ClosePaperPositionRequest(BaseModel):
    position_id: str = Field(..., min_length=1, max_length=64)
    exit_price: Optional[float] = None

    @field_validator("exit_price")
    @classmethod
    def _v_exit_price(cls, v: Optional[float]) -> Optional[float]:
        return validate_finite_float(v, min_val=1e-8, max_val=100_000_000.0)

@router.post("/initialize", response_model=PaperAccountState, dependencies=[Depends(require_admin)])
async def initialize_account(req: InitializePaperAccountRequest):
    """
    Initialize or configure paper trading capital, leverage limits, and quote currency.
    """
    state = paper_engine.initialize(
        initial_balance=req.initial_balance,
        quote_currency=req.quote_currency,
        default_allocation_pct=req.default_allocation_pct,
        max_leverage=req.max_leverage,
    )
    return state

@router.get("/state", response_model=PaperAccountState, dependencies=[Depends(require_authenticated_user)])
async def get_account_state(limit: Optional[int] = None):
    """
    Returns live portfolio balance, open positions, unrealized PnL, win rate, and trade logs.
    """
    return paper_engine.get_state(limit=limit)

@router.post("/order", response_model=PaperPosition, dependencies=[Depends(require_admin)])
async def place_order(order: PlacePaperOrderRequest):
    """
    Executes a virtual market or limit order with user leverage and custom TP/SL.
    """
    # Fetch current price from symbol resolver database if not specified
    res = symbol_resolver.resolve(order.symbol, preferred_quote="USDT", limit=1)
    market_price = res.best_match.current_price if res.best_match else (order.entry_price or 64800.0)
    
    position = paper_engine.execute_order(order, market_price)
    return position

@router.post("/close", response_model=PaperAccountState, dependencies=[Depends(require_admin)])
async def close_position(req: ClosePaperPositionRequest):
    """
    Manually closes an open paper position at live market price and persists updated account state.
    """
    pos = paper_engine.open_positions.get(req.position_id)
    if not pos:
        raise HTTPException(status_code=404, detail=f"Open position {req.position_id} not found")

    try:
        symbol_resolver.refresh_live_binance_prices()
    except Exception:
        pass
    res = symbol_resolver.resolve(pos.symbol, preferred_quote="USDT", limit=1)
    market_price = (
        res.best_match.current_price
        if res and res.best_match and res.best_match.current_price
        else (req.exit_price or pos.current_price or pos.entry_price)
    )
    record = paper_engine.close_position_manually(req.position_id, float(market_price))
    if not record:
        raise HTTPException(status_code=404, detail=f"Failed to close position {req.position_id}")
    return paper_engine.get_state()

@router.post("/reset", response_model=PaperAccountState, dependencies=[Depends(require_admin)])
async def reset_account():
    """
    Resets paper trading account back to $10,000 baseline.
    """
    return paper_engine.initialize(initial_balance=10000.0)

@router.get("/learnings", dependencies=[Depends(require_authenticated_user)])
async def get_trade_learnings():
    """
    Returns persistent self-learning post-mortem memory and failure/success rules.
    """
    from backend.services.learning_memory import learning_memory_service
    return {"status": "success", "count": len(learning_memory_service.learnings), "learnings": [l.dict() for l in learning_memory_service.learnings[::-1]]}
