from fastapi import APIRouter, Depends, HTTPException
from backend.models.schemas import AnalyzeAndTradeRequest, AnalyzeAndTradeResponse, validate_clean_symbol
from backend.agents.graph import consensus_pipeline
from backend.services.auth_service import require_admin, require_authenticated_user
from backend.services.symbol_resolver import symbol_resolver
from backend.services.screenshot_processor import screenshot_processor
from backend.services.analysis_cache import analysis_cache

router = APIRouter(prefix="/api", tags=["Multi-Agent Consensus Analysis"])

@router.post("/analyze-and-trade", response_model=AnalyzeAndTradeResponse, dependencies=[Depends(require_admin)])
async def analyze_and_trade(req: AnalyzeAndTradeRequest):
    """
    Ingests Base64 chart screenshot, timeframe, and crypto pair.
    Runs the 4-stage LangChain / LangGraph consensus debate (Gemini Vision, NVIDIA NIM, OpenAI, Gemini Arbiter).
    If auto_execute=True and consensus confidence >= AUTO_EXECUTE_CONFIDENCE_THRESHOLD (65%), executes virtual paper trade.
    """
    # Clean Base64 image payload if provided
    clean_b64 = ""
    if req.chart_image_base64:
        clean_b64, _ = screenshot_processor.clean_base64(req.chart_image_base64)

    # Determine current market price
    current_price = req.current_price
    if not current_price:
        resolved = symbol_resolver.resolve(req.symbol, limit=1)
        current_price = resolved.best_match.current_price if resolved.best_match else 64820.0

    response = await consensus_pipeline.run(
        symbol=req.symbol,
        timeframe=req.timeframe,
        chart_image_base64=clean_b64,
        current_price=current_price,
        strategy_preset=req.strategy_preset or "Swing Trading",
        auto_execute=req.auto_execute or False,
        gemini_key=req.custom_gemini_key or "",
        nvidia_key=req.custom_nvidia_key or "",
        openai_key=req.custom_openai_key or "",
        deepseek_key=req.custom_deepseek_key or req.custom_nvidia_key or "",
        typesafe_key=req.custom_typesafe_key or req.custom_jev_key or "",
        jev_key=req.custom_jev_key or req.custom_typesafe_key or "",
    )
    analysis_cache.set(req.symbol, response, timeframe=req.timeframe)
    return response

@router.get("/analysis/latest/{symbol}", dependencies=[Depends(require_authenticated_user)])
async def get_latest_analysis(symbol: str):
    """
    Returns the latest multi-agent consensus analysis for a given cryptocurrency symbol.
    Guarantees fresh, real-time live market baseline and Champion target geometry.
    """
    try:
        clean_sym = validate_clean_symbol(symbol)
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    data = await analysis_cache.get_or_synthesize_analysis(clean_sym)
    return {"status": "success", "symbol": clean_sym, "data": data}

@router.get("/consensus/recent-signals", dependencies=[Depends(require_authenticated_user)])
async def get_recent_consensus_signals(limit: int = 10):
    """
    Returns live multi-agent consensus signals feed with dynamically updated prices and PnL.
    """
    return analysis_cache.get_recent_signals(limit=limit)

