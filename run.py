"""
Entry point for the Crypto Futures Signal Engine.
Supports both FastAPI server mode and direct signal engine mode.
"""

import argparse
import asyncio
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_fastapi():
    """Run the FastAPI server."""
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )


async def run_engine_only():
    """Run only the signal engine (no API server)."""
    from app.orchestrator import SignalEngineOrchestrator
    from app.signal_logger import setup_logging
    
    setup_logging()
    
    orchestrator = SignalEngineOrchestrator()
    
    try:
        await orchestrator.start()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        await orchestrator.stop()


def main():
    parser = argparse.ArgumentParser(
        description="Crypto Futures Signal Engine"
    )
    parser.add_argument(
        "--mode",
        choices=["api", "engine"],
        default="api",
        help="Run mode: 'api' for FastAPI server, 'engine' for signal engine only"
    )
    parser.add_argument(
        "--balance",
        type=float,
        default=10000.0,
        help="Initial account balance (default: 10000)"
    )
    
    args = parser.parse_args()
    
    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║         CRYPTO FUTURES SIGNAL ENGINE v1.0                 ║
    ║                                                           ║
    ║  Production-grade signal generation with:                 ║
    ║  • Multi-agent architecture (5 specialized agents)        ║
    ║  • Real-time Binance Futures data                        ║
    ║  • Risk management system                                 ║
    ║  • Telegram signal delivery                              ║
    ╚═══════════════════════════════════════════════════════════╝
    """)
    
    if args.mode == "api":
        print("Starting FastAPI server on http://0.0.0.0:8000")
        print("API Documentation: http://localhost:8000/docs")
        run_fastapi()
    else:
        print("Starting Signal Engine (standalone mode)")
        asyncio.run(run_engine_only())


if __name__ == "__main__":
    main()
