from fastapi import APIRouter, Depends
from backend.models.schemas import SymbolSearchRequest, SymbolSearchResponse
from backend.services.auth_service import require_authenticated_user
from backend.services.symbol_resolver import symbol_resolver

router = APIRouter(prefix="/api", tags=["Symbol Search"])

@router.post("/search-symbol", response_model=SymbolSearchResponse, dependencies=[Depends(require_authenticated_user)])
async def search_symbol(req: SymbolSearchRequest):
    """
    Approximate / Fuzzy search for crypto symbols using RapidFuzz.
    Supports colloquial names like 'sol', 'solana', 'btc', 'ether'.
    """
    return symbol_resolver.resolve(
        query=req.query,
        preferred_quote=req.preferred_quote or "USDT",
        limit=req.limit or 6
    )

@router.get("/supported-assets", dependencies=[Depends(require_authenticated_user)])
async def get_supported_assets():
    """
    Returns curated list of primary trading assets with real-time Binance prices and 24h stats.
    """
    assets = symbol_resolver.get_curated_assets()
    return {"status": "success", "assets": assets}
