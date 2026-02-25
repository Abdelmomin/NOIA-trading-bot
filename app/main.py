"""
FastAPI Application - REST API for the signal engine.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.orchestrator import SignalEngineOrchestrator
from app.signal_logger import setup_logging

logger = logging.getLogger(__name__)

# Global orchestrator instance
orchestrator: Optional[SignalEngineOrchestrator] = None


class AnalyzeRequest(BaseModel):
    symbol: str


class StatusResponse(BaseModel):
    is_running: bool
    tracked_symbols: int
    symbols: list
    risk_status: dict
    signal_stats: dict


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app."""
    global orchestrator
    
    # Startup
    setup_logging()
    logger.info("Starting Crypto Futures Signal Engine...")
    
    orchestrator = SignalEngineOrchestrator()
    
    # Start orchestrator in background
    asyncio.create_task(orchestrator.start())
    
    yield
    
    # Shutdown
    if orchestrator:
        await orchestrator.stop()
    logger.info("Signal Engine shutdown complete")


app = FastAPI(
    title="Crypto Futures Signal Engine",
    description="Production-grade crypto futures signal engine with multi-agent architecture",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "message": "Crypto Futures Signal Engine is running"}


@app.get("/status", response_model=StatusResponse)
async def get_status():
    """Get current engine status."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    return orchestrator.get_status()


@app.get("/symbols")
async def get_symbols():
    """Get list of tracked symbols."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    return {
        "symbols": orchestrator.market_engine.top_symbols,
        "count": len(orchestrator.market_engine.top_symbols)
    }


@app.get("/market/{symbol}")
async def get_market_state(symbol: str):
    """Get market state for a specific symbol."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    symbol = symbol.upper()
    state = orchestrator.market_engine.get_market_state(symbol)
    
    if not state:
        raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")
    
    # Calculate indicators
    indicators = orchestrator.indicator_engine.calculate_all(
        state.candles,
        state.funding_rate
    )
    
    return {
        "symbol": symbol,
        "last_update": state.last_update.isoformat() if state.last_update else None,
        "funding_rate": state.funding_rate,
        "open_interest": state.open_interest,
        "candle_count": len(state.candles),
        "indicators": {
            k: round(v, 8) if isinstance(v, float) else v
            for k, v in indicators.items()
            if k != "candles"
        }
    }


@app.post("/analyze/{symbol}")
async def analyze_symbol(symbol: str):
    """Manually trigger analysis for a symbol."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    symbol = symbol.upper()
    
    try:
        signal = await orchestrator.manual_analysis(symbol)
        
        if not signal:
            raise HTTPException(status_code=404, detail=f"Symbol {symbol} not found")
        
        return {
            "symbol": symbol,
            "signal": signal.to_dict()
        }
    except Exception as e:
        logger.error(f"Error analyzing {symbol}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/signals/recent")
async def get_recent_signals(count: int = 10):
    """Get recent signals."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    signals = orchestrator.signal_logger.get_recent_signals(count)
    return {"signals": signals, "count": len(signals)}


@app.get("/signals/stats")
async def get_signal_stats():
    """Get signal statistics."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    return orchestrator.signal_logger.get_signal_stats()


@app.get("/risk/status")
async def get_risk_status():
    """Get risk management status."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    return orchestrator.risk_engine.get_status()


@app.post("/risk/update-balance")
async def update_balance(balance: float):
    """Update account balance."""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="Engine not initialized")
    
    if balance <= 0:
        raise HTTPException(status_code=400, detail="Balance must be positive")
    
    orchestrator.risk_engine.update_balance(balance)
    return {"message": f"Balance updated to {balance}", "new_balance": balance}


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler."""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)}
    )
