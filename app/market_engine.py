"""
Market Engine - WebSocket connection to Binance Futures.
Handles real-time market data streaming and maintains rolling dataframes.
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Callable

import aiohttp
import pandas as pd

from app.config import (
    BINANCE_WS_URL,
    BINANCE_REST_URL,
    TOP_PAIRS_COUNT,
    ROLLING_WINDOW_SIZE,
    CANDLE_TIMEFRAME
)

logger = logging.getLogger(__name__)


class MarketState:
    """Represents the current market state for a symbol."""
    
    def __init__(self, symbol: str):
        self.symbol = symbol
        self.candles = pd.DataFrame(columns=[
            "timestamp", "open", "high", "low", "close", "volume"
        ])
        self.funding_rate: float = 0.0
        self.open_interest: float = 0.0
        self.last_update: Optional[datetime] = None
        self.indicators: Dict = {}
    
    def update_candle(self, candle_data: Dict):
        """Update or append candle data."""
        timestamp = candle_data["timestamp"]
        
        # Check if this candle already exists (update) or is new (append)
        if len(self.candles) > 0 and self.candles.iloc[-1]["timestamp"] == timestamp:
            # Update existing candle (live update within same minute)
            # Use loc with index to properly update the row
            idx = self.candles.index[-1]
            for key, value in candle_data.items():
                self.candles.at[idx, key] = value
        else:
            # Append new candle - this means a new minute started
            new_row = pd.DataFrame([candle_data])
            self.candles = pd.concat([self.candles, new_row], ignore_index=True)
            
            # Keep only rolling window
            if len(self.candles) > ROLLING_WINDOW_SIZE:
                self.candles = self.candles.iloc[-ROLLING_WINDOW_SIZE:].reset_index(drop=True)
        
        self.last_update = datetime.now()
    
    def to_dict(self) -> Dict:
        """Convert market state to dictionary for agents."""
        return {
            "symbol": self.symbol,
            "candles": self.candles.copy(),
            "funding_rate": self.funding_rate,
            "open_interest": self.open_interest,
            "last_update": self.last_update,
            "indicators": self.indicators.copy()
        }


class MarketEngine:
    """
    Handles WebSocket connections to Binance Futures.
    Maintains real-time market data for top trading pairs.
    """
    
    def __init__(self):
        self.market_states: Dict[str, MarketState] = {}
        self.top_symbols: List[str] = []
        self.ws_session: Optional[aiohttp.ClientSession] = None
        self.ws_connection = None
        self.is_running: bool = False
        self.on_candle_update: Optional[Callable] = None
        self._reconnect_delay = 5
        self._ws_message_count = 0  # Track WS messages received
        self._candle_close_count = 0  # Track candle closes
    
    async def initialize(self):
        """Initialize the market engine."""
        logger.info("Initializing Market Engine...")
        await self.fetch_top_symbols()
        await self.fetch_initial_candles()
        await self.fetch_funding_rates()
        logger.info(f"Market Engine initialized with {len(self.top_symbols)} symbols")
    
    async def fetch_top_symbols(self):
        """Fetch top trading pairs by 24h volume."""
        url = f"{BINANCE_REST_URL}/fapi/v1/ticker/24hr"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # Filter USDT perpetuals and sort by volume
                        usdt_pairs = [
                            item for item in data 
                            if item["symbol"].endswith("USDT") 
                            and not item["symbol"].endswith("_PERP")
                        ]
                        
                        # Sort by quote volume (USDT volume)
                        sorted_pairs = sorted(
                            usdt_pairs,
                            key=lambda x: float(x["quoteVolume"]),
                            reverse=True
                        )
                        
                        # Take top N symbols
                        self.top_symbols = [
                            item["symbol"] for item in sorted_pairs[:TOP_PAIRS_COUNT]
                        ]
                        
                        # Initialize market states
                        for symbol in self.top_symbols:
                            self.market_states[symbol] = MarketState(symbol)
                        
                        logger.info(f"Top {TOP_PAIRS_COUNT} symbols: {self.top_symbols}")
                    else:
                        logger.error(f"Failed to fetch symbols: {response.status}")
        except Exception as e:
            logger.error(f"Error fetching top symbols: {e}")
            raise
    
    async def fetch_initial_candles(self):
        """Fetch historical candles for all symbols."""
        async with aiohttp.ClientSession() as session:
            tasks = []
            for symbol in self.top_symbols:
                tasks.append(self._fetch_symbol_candles(session, symbol))
            
            await asyncio.gather(*tasks)
    
    async def _fetch_symbol_candles(self, session: aiohttp.ClientSession, symbol: str):
        """Fetch historical candles for a single symbol."""
        url = f"{BINANCE_REST_URL}/fapi/v1/klines"
        params = {
            "symbol": symbol,
            "interval": CANDLE_TIMEFRAME,
            "limit": ROLLING_WINDOW_SIZE
        }
        
        try:
            async with session.get(url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    candles = []
                    for candle in data:
                        candles.append({
                            "timestamp": candle[0],
                            "open": float(candle[1]),
                            "high": float(candle[2]),
                            "low": float(candle[3]),
                            "close": float(candle[4]),
                            "volume": float(candle[5])
                        })
                    
                    self.market_states[symbol].candles = pd.DataFrame(candles)
                    logger.debug(f"Loaded {len(candles)} candles for {symbol}")
                else:
                    logger.error(f"Failed to fetch candles for {symbol}: {response.status}")
        except Exception as e:
            logger.error(f"Error fetching candles for {symbol}: {e}")
    
    async def fetch_funding_rates(self):
        """Fetch current funding rates for all symbols."""
        url = f"{BINANCE_REST_URL}/fapi/v1/premiumIndex"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        for item in data:
                            symbol = item["symbol"]
                            if symbol in self.market_states:
                                self.market_states[symbol].funding_rate = float(item["lastFundingRate"])
                        
                        logger.debug("Funding rates updated")
                    else:
                        logger.error(f"Failed to fetch funding rates: {response.status}")
        except Exception as e:
            logger.error(f"Error fetching funding rates: {e}")
    
    async def fetch_open_interest(self):
        """Fetch open interest for all symbols."""
        async with aiohttp.ClientSession() as session:
            for symbol in self.top_symbols:
                url = f"{BINANCE_REST_URL}/fapi/v1/openInterest"
                params = {"symbol": symbol}
                
                try:
                    async with session.get(url, params=params) as response:
                        if response.status == 200:
                            data = await response.json()
                            self.market_states[symbol].open_interest = float(data["openInterest"])
                except Exception as e:
                    logger.error(f"Error fetching OI for {symbol}: {e}")
    
    async def start_websocket(self):
        """Start WebSocket connection for real-time data with improved reconnection."""
        self.is_running = True
        
        # Build combined stream URL for all symbols
        streams = [f"{symbol.lower()}@kline_{CANDLE_TIMEFRAME}" for symbol in self.top_symbols]
        stream_url = f"{BINANCE_WS_URL}/stream?streams={'/'.join(streams)}"
        
        consecutive_errors = 0
        max_consecutive_errors = 10
        
        while self.is_running:
            try:
                timeout = aiohttp.ClientTimeout(total=None, sock_read=30)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.ws_connect(
                        stream_url,
                        heartbeat=20,
                        receive_timeout=30
                    ) as ws:
                        logger.info("WebSocket connected successfully")
                        self._reconnect_delay = 5
                        consecutive_errors = 0
                        
                        # Send ping periodically to keep connection alive
                        last_ping = asyncio.get_event_loop().time()
                        
                        async for msg in ws:
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                await self._handle_ws_message(msg.data)
                                
                                # Check if we need to send a ping
                                current_time = asyncio.get_event_loop().time()
                                if current_time - last_ping > 180:  # Every 3 minutes
                                    await ws.ping()
                                    last_ping = current_time
                                    
                            elif msg.type == aiohttp.WSMsgType.PING:
                                await ws.pong(msg.data)
                            elif msg.type == aiohttp.WSMsgType.PONG:
                                pass  # Pong received
                            elif msg.type == aiohttp.WSMsgType.ERROR:
                                logger.error(f"WebSocket error: {ws.exception()}")
                                break
                            elif msg.type == aiohttp.WSMsgType.CLOSED:
                                logger.warning("WebSocket closed by server")
                                break
                            elif msg.type == aiohttp.WSMsgType.CLOSE:
                                logger.warning(f"WebSocket close frame received: {msg.data}")
                                break
                                
            except asyncio.TimeoutError:
                logger.warning("WebSocket timeout, reconnecting...")
                consecutive_errors += 1
            except aiohttp.ClientError as e:
                logger.error(f"WebSocket client error: {e}")
                consecutive_errors += 1
            except Exception as e:
                logger.error(f"WebSocket unexpected error: {e}")
                consecutive_errors += 1
            
            if not self.is_running:
                break
                
            # Check if we should refresh symbols list due to too many errors
            if consecutive_errors >= max_consecutive_errors:
                logger.warning("Too many consecutive errors, refreshing symbols...")
                try:
                    await self.fetch_top_symbols()
                    consecutive_errors = 0
                except Exception as e:
                    logger.error(f"Failed to refresh symbols: {e}")
            
            # Exponential backoff with jitter
            import random
            jitter = random.uniform(0.5, 1.5)
            delay = min(self._reconnect_delay * jitter, 60)
            logger.info(f"Reconnecting in {delay:.1f}s (attempt after {consecutive_errors} errors)...")
            await asyncio.sleep(delay)
            self._reconnect_delay = min(self._reconnect_delay * 1.5, 60)
    
    async def _handle_ws_message(self, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            self._ws_message_count += 1
            
            # Log first raw message to see structure
            if self._ws_message_count == 1:
                logger.info(f"RAW WS MESSAGE: {message[:500]}")
            
            # Log every 1000 messages to confirm WS is working
            if self._ws_message_count % 1000 == 0:
                logger.info(f"WebSocket health: {self._ws_message_count} messages received, {self._candle_close_count} candles closed")
            
            # Handle both combined stream format (with "data" wrapper) and direct format
            if "data" in data:
                # Combined stream format: {"stream": "...", "data": {...}}
                stream_data = data["data"]
            elif "e" in data:
                # Direct stream format: {"e": "kline", "k": {...}, ...}
                stream_data = data
            else:
                if self._ws_message_count <= 3:
                    logger.warning(f"Unknown WS message format: {list(data.keys())}")
                return
            
            if "k" in stream_data:  # Kline data
                kline = stream_data["k"]
                symbol = kline["s"]
                is_closed = kline.get("x", False)
                
                # Debug: log first few messages
                if self._ws_message_count <= 3:
                    logger.info(f"WS kline [{symbol}]: x={is_closed}, interval={kline.get('i')}, close={kline.get('c')}")
                
                if symbol in self.market_states:
                    candle_data = {
                        "timestamp": kline["t"],
                        "open": float(kline["o"]),
                        "high": float(kline["h"]),
                        "low": float(kline["l"]),
                        "close": float(kline["c"]),
                        "volume": float(kline["v"])
                    }
                    
                    self.market_states[symbol].update_candle(candle_data)
                    
                    # Trigger callback if candle is closed
                    if is_closed and self.on_candle_update:
                        self._candle_close_count += 1
                        logger.info(f"[{symbol}] CANDLE CLOSED @ {candle_data['close']:.4f}, vol={candle_data['volume']:.0f}")
                        await self.on_candle_update(symbol, self.market_states[symbol])
                            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse WS message: {e}")
        except Exception as e:
            logger.error(f"Error handling WS message: {e}")
    
    async def stop(self):
        """Stop the WebSocket connection."""
        self.is_running = False
        logger.info("Market Engine stopped")
    
    def get_market_state(self, symbol: str) -> Optional[MarketState]:
        """Get market state for a symbol."""
        return self.market_states.get(symbol)
    
    def get_all_market_states(self) -> Dict[str, MarketState]:
        """Get all market states."""
        return self.market_states
    
    async def run_periodic_updates(self):
        """Run periodic updates for funding rates and open interest."""
        while self.is_running:
            try:
                await self.fetch_funding_rates()
                await self.fetch_open_interest()
            except Exception as e:
                logger.error(f"Error in periodic updates: {e}")
            
            # Update every 5 minutes
            await asyncio.sleep(300)
