"""
Signal Engine Orchestrator - Main engine that coordinates all components.
"""

import asyncio
import logging
import aiohttp
from typing import Dict, List, Optional

from app.market_engine import MarketEngine, MarketState
from app.indicator_engine import IndicatorEngine
from app.agents import (
    MomentumAgent,
    MeanReversionAgent,
    BreakoutAgent,
    VolumeSpikeAgent,
    FundingRateBiasAgent,
    AgentSignal
)
from app.meta_decision_agent import MetaDecisionAgent, FinalSignal
from app.risk_engine import RiskManagementEngine
from app.telegram_sender import TelegramSignalSender
from app.telegram_bot import TelegramBotHandler
from app.signal_logger import SignalLogger, setup_logging
from app.skill_loader import get_skill_loader, SkillLoader
from app.mtf_engine import get_mtf_engine, MTFEngine, MTFAnalysis
from app.config import BINANCE_REST_URL, CANDLE_TIMEFRAME

logger = logging.getLogger(__name__)


class SignalEngineOrchestrator:
    """
    Main orchestrator that coordinates all signal engine components.
    """
    
    def __init__(self, account_balance: float = 10000.0):
        # Load skill files first
        self.skill_loader = get_skill_loader()
        skills_config = self.skill_loader.get_config_dict()
        
        # Initialize components
        self.market_engine = MarketEngine()
        self.indicator_engine = IndicatorEngine()
        self.mtf_engine = get_mtf_engine()  # Multi-timeframe analysis
        
        # Initialize agents
        self.agents = [
            MomentumAgent(),
            MeanReversionAgent(),
            BreakoutAgent(),
            VolumeSpikeAgent(),
            FundingRateBiasAgent()
        ]
        
        # Meta decision and risk
        self.meta_agent = MetaDecisionAgent()
        self.risk_engine = RiskManagementEngine(account_balance)
        
        # Apply skill-based configuration to risk engine
        if self.skill_loader.risk_rules:
            self.risk_engine.max_risk_per_trade = self.skill_loader.risk_rules.max_risk_per_trade
            self.risk_engine.max_total_exposure = self.skill_loader.risk_rules.max_exposure
            self.risk_engine.consecutive_loss_limit = self.skill_loader.risk_rules.consecutive_loss_limit
            self.risk_engine.cooldown_minutes = self.skill_loader.risk_rules.cooldown_minutes
        
        # Output handlers
        self.telegram_sender = TelegramSignalSender()
        self.signal_logger = SignalLogger()
        
        # Telegram bot handler (for commands)
        self.telegram_bot = TelegramBotHandler(orchestrator=self)
        
        # State
        self.is_running = False
        self.is_paused = False  # Pause/resume support
        self.last_signal_time: Dict[str, float] = {}
        self.mtf_cache: Dict[str, MTFAnalysis] = {}  # Cache MTF analysis
        
        # Signal cooldown from skill rules (reduced for more active scanning)
        if self.skill_loader.agent_behavior:
            self.signal_cooldown = self.skill_loader.agent_behavior.signal_cooldown_minutes * 60
            logger.info(f"Signal cooldown set to {self.skill_loader.agent_behavior.signal_cooldown_minutes} minutes from skill rules")
        else:
            self.signal_cooldown = 180  # 3 minutes between signals per symbol
            logger.info("Using default 3 minute signal cooldown")
        
        # MTF analysis settings
        self.use_mtf_filter = True  # Enable/disable MTF filtering
        self.mtf_strict_mode = False  # Strict mode requires strong alignment
    
    async def start(self):
        """Start the signal engine."""
        logger.info("Starting Signal Engine Orchestrator...")
        
        # Initialize market engine
        await self.market_engine.initialize()
        
        # Set callback for candle updates
        self.market_engine.on_candle_update = self.on_candle_closed
        
        # Initialize and start Telegram bot
        try:
            await self.telegram_bot.initialize()
            logger.info("Telegram bot initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize Telegram bot: {e}")
        
        self.is_running = True
        
        # Send startup notification to Telegram
        try:
            symbols_count = len(self.market_engine.top_symbols)
            await self.telegram_sender.send_startup_notification(symbols_count)
            logger.info("Startup notification sent to Telegram")
        except Exception as e:
            logger.warning(f"Failed to send startup notification: {e}")
        
        # Start background tasks
        tasks = [
            self.market_engine.start_websocket(),
            self.market_engine.run_periodic_updates(),
            self._run_analysis_loop(),
            self._run_tp_sl_monitor()  # Add TP/SL monitoring loop
        ]
        
        # Add Telegram bot polling if initialized
        if self.telegram_bot.application:
            tasks.append(self._run_telegram_bot())
        
        logger.info("Signal Engine started successfully")
        
        await asyncio.gather(*tasks)
    
    async def stop(self):
        """Stop the signal engine."""
        self.is_running = False
        await self.market_engine.stop()
        
        # Stop Telegram bot
        try:
            await self.telegram_bot.stop()
        except Exception as e:
            logger.warning(f"Error stopping Telegram bot: {e}")
        
        logger.info("Signal Engine stopped")
    
    async def _run_telegram_bot(self):
        """Run Telegram bot polling."""
        try:
            await self.telegram_bot.start()
        except Exception as e:
            logger.error(f"Telegram bot error: {e}")
    
    async def on_candle_closed(self, symbol: str, market_state: MarketState):
        """Callback when a candle closes."""
        try:
            await self.analyze_symbol(symbol, market_state)
        except Exception as e:
            logger.error(f"Error analyzing {symbol}: {e}")
    
    async def analyze_symbol(self, symbol: str, market_state: MarketState):
        """Analyze a symbol and potentially generate a signal."""
        
        # Check if paused
        if self.is_paused:
            return
        
        # Check signal cooldown
        if not self._can_signal(symbol):
            logger.debug(f"[{symbol}] Skipping - in cooldown")
            return
        
        # Calculate indicators
        indicators = self.indicator_engine.calculate_all(
            market_state.candles,
            market_state.funding_rate
        )
        
        if not indicators:
            logger.debug(f"[{symbol}] Skipping - no indicators calculated")
            return
        
        logger.debug(f"[{symbol}] Analyzing - RSI: {indicators.get('rsi_14', 0):.1f}, Price: {indicators.get('current_price', 0):.2f}")
        
        # Get signals from all agents
        agent_signals: List[AgentSignal] = []
        agent_debug = []
        for agent in self.agents:
            try:
                signal = agent.analyze(symbol, indicators)
                agent_signals.append(signal)
                # Debug logging for agent decisions
                agent_debug.append(f"{agent.name[:3]}:{signal.action[0]}({signal.confidence:.2f})")
            except Exception as e:
                logger.error(f"Agent {agent.name} error: {e}")
        
        logger.debug(f"[{symbol}] Agents: {' | '.join(agent_debug)}")
        
        # Meta decision
        final_signal = self.meta_agent.make_decision(
            symbol, agent_signals, indicators
        )
        
        # Apply MTF analysis if enabled and signal is valid
        if self.use_mtf_filter and final_signal.is_valid:
            final_signal = await self._apply_mtf_analysis(final_signal, market_state.funding_rate)
        
        # Process the signal
        await self._process_signal(final_signal, indicators)
    
    async def _apply_mtf_analysis(
        self,
        signal: FinalSignal,
        funding_rate: float
    ) -> FinalSignal:
        """Apply multi-timeframe analysis to adjust/filter signal."""
        try:
            # Get MTF analysis (cached for 60 seconds)
            mtf_analysis = await self.mtf_engine.analyze_symbol(signal.symbol, funding_rate)
            
            # Cache the analysis
            self.mtf_cache[signal.symbol] = mtf_analysis
            
            # Check if signal should be filtered
            should_filter, filter_reason = self.mtf_engine.should_filter_signal(
                signal.direction,
                mtf_analysis,
                strict_mode=self.mtf_strict_mode
            )
            
            if should_filter:
                logger.info(f"MTF filter rejected {signal.symbol} {signal.direction}: {filter_reason}")
                return FinalSignal(
                    symbol=signal.symbol,
                    direction=signal.direction,
                    entry=signal.entry,
                    sl=signal.sl,
                    tp=signal.tp,
                    confidence=signal.confidence,
                    risk_percent=signal.risk_percent,
                    reasoning=signal.reasoning,
                    agent_votes=signal.agent_votes,
                    is_valid=False,
                    rejection_reason=f"MTF: {filter_reason}"
                )
            
            # Adjust confidence based on MTF
            adjusted_confidence = self.mtf_engine.adjust_signal_confidence(
                signal.confidence,
                signal.direction,
                mtf_analysis
            )
            
            # Add MTF info to reasoning
            mtf_reasoning = (
                f" | MTF: {mtf_analysis.primary_trend} trend, "
                f"{mtf_analysis.trend_alignment:.0%} aligned, "
                f"HTF bias: {mtf_analysis.higher_tf_bias}"
            )
            
            return FinalSignal(
                symbol=signal.symbol,
                direction=signal.direction,
                entry=signal.entry,
                sl=signal.sl,
                tp=signal.tp,
                confidence=adjusted_confidence,
                risk_percent=signal.risk_percent,
                reasoning=signal.reasoning + mtf_reasoning,
                agent_votes=signal.agent_votes,
                is_valid=True
            )
            
        except Exception as e:
            logger.error(f"Error in MTF analysis for {signal.symbol}: {e}")
            return signal  # Return original signal if MTF fails
    
    async def _process_signal(self, signal: FinalSignal, indicators: Dict):
        """Process a final signal through risk management and output."""
        
        if not signal.is_valid:
            # Log rejected signal
            self.signal_logger.log_rejected_signal(
                signal,
                signal.rejection_reason or "Unknown",
                indicators
            )
            return
        
        # Risk check
        risk_result = self.risk_engine.check_signal(signal, indicators)
        
        if not risk_result.is_allowed:
            # Log risk rejection
            self.signal_logger.log_rejected_signal(
                signal,
                risk_result.rejection_reason or "Risk check failed",
                indicators
            )
            return
        
        # Signal approved!
        approved_signal = risk_result.adjusted_signal or signal
        
        logger.info(f"✅ SIGNAL APPROVED: {approved_signal.symbol} {approved_signal.direction} @ {approved_signal.entry}")
        
        # Log the signal with timeframe
        self.signal_logger.log_signal(
            approved_signal, 
            risk_result, 
            indicators,
            timeframe=CANDLE_TIMEFRAME
        )
        
        # Record position (for tracking)
        self.risk_engine.open_position(
            approved_signal,
            risk_result.position_size,
            risk_result.risk_amount
        )
        
        # Update signal cooldown
        self._record_signal_time(approved_signal.symbol)
        
        # Send to Telegram with timeframe
        logger.info(f"📤 Sending signal to Telegram for {approved_signal.symbol}...")
        try:
            telegram_sent = await self.telegram_sender.send_signal(
                approved_signal, 
                risk_result,
                timeframe=CANDLE_TIMEFRAME
            )
            if telegram_sent:
                logger.info(f"✅ Telegram notification sent for {approved_signal.symbol}")
            else:
                logger.warning(f"⚠️ Telegram notification FAILED for {approved_signal.symbol}")
        except Exception as e:
            logger.error(f"❌ Telegram send error: {e}")
        
        logger.info(
            f"SIGNAL: {approved_signal.symbol} {approved_signal.direction} "
            f"@ {approved_signal.entry:.8f} (Conf: {approved_signal.confidence:.2f})"
        )
    
    async def _run_analysis_loop(self):
        """Run periodic full analysis of all symbols."""
        analysis_count = 0
        last_prices = {}  # Track last seen prices
        
        while self.is_running:
            try:
                # Every 60 seconds, do a full scan
                await asyncio.sleep(60)
                
                analysis_count += 1
                states = self.market_engine.get_all_market_states()
                logger.info(f"[Scan #{analysis_count}] Running full market scan on {len(states)} symbols...")
                
                valid_count = 0
                price_changes = 0
                
                for symbol, state in states.items():
                    if state.candles is not None and len(state.candles) >= 50:
                        valid_count += 1
                        
                        # Get current price from latest candle
                        current_price = float(state.candles.iloc[-1]["close"])
                        last_price = last_prices.get(symbol, current_price)
                        
                        # Check if price changed
                        if current_price != last_price:
                            price_changes += 1
                        
                        last_prices[symbol] = current_price
                        
                        # Log first symbol's data each scan
                        if valid_count == 1:
                            last_candle = state.candles.iloc[-1]
                            logger.info(
                                f"[{symbol}] Price: {current_price:.2f} (was {last_price:.2f}), "
                                f"Volume: {last_candle['volume']:.0f}, "
                                f"Last update: {state.last_update}"
                            )
                        
                        await self.analyze_symbol(symbol, state)
                        await asyncio.sleep(0.1)
                
                logger.info(f"[Scan #{analysis_count}] Analyzed {valid_count} symbols, {price_changes} had price changes")
                        
            except Exception as e:
                logger.error(f"Error in analysis loop: {e}")
    
    def _can_signal(self, symbol: str) -> bool:
        """Check if we can signal for this symbol (cooldown check)."""
        import time
        current_time = time.time()
        last_time = self.last_signal_time.get(symbol, 0)
        return (current_time - last_time) > self.signal_cooldown
    
    def _record_signal_time(self, symbol: str):
        """Record the time of a signal for cooldown tracking."""
        import time
        self.last_signal_time[symbol] = time.time()
    
    def get_status(self) -> Dict:
        """Get current engine status."""
        return {
            "is_running": self.is_running,
            "is_paused": self.is_paused,
            "tracked_symbols": len(self.market_engine.top_symbols),
            "symbols": self.market_engine.top_symbols,
            "risk_status": self.risk_engine.get_status(),
            "signal_stats": self.signal_logger.get_signal_stats(),
            "mtf_enabled": self.use_mtf_filter,
            "mtf_strict_mode": self.mtf_strict_mode
        }
    
    async def manual_analysis(self, symbol: str) -> Optional[FinalSignal]:
        """Manually trigger analysis for a symbol."""
        state = self.market_engine.get_market_state(symbol)
        if not state:
            return None
        
        indicators = self.indicator_engine.calculate_all(
            state.candles,
            state.funding_rate
        )
        
        agent_signals = []
        for agent in self.agents:
            signal = agent.analyze(symbol, indicators)
            agent_signals.append(signal)
        
        final_signal = self.meta_agent.make_decision(symbol, agent_signals, indicators)
        
        # Apply MTF analysis
        if self.use_mtf_filter and final_signal.is_valid:
            final_signal = await self._apply_mtf_analysis(final_signal, state.funding_rate)
        
        return final_signal
    
    async def get_mtf_analysis(self, symbol: str) -> Optional[MTFAnalysis]:
        """Get multi-timeframe analysis for a symbol."""
        try:
            state = self.market_engine.get_market_state(symbol)
            funding_rate = state.funding_rate if state else 0.0
            return await self.mtf_engine.analyze_symbol(symbol, funding_rate)
        except Exception as e:
            logger.error(f"Error getting MTF analysis for {symbol}: {e}")
            return None
    
    def pause(self):
        """Pause signal generation."""
        self.is_paused = True
        logger.info("Signal engine paused")
    
    def resume(self):
        """Resume signal generation."""
        self.is_paused = False
        logger.info("Signal engine resumed")
    
    def set_mtf_mode(self, enabled: bool, strict: bool = False):
        """Configure MTF analysis mode."""
        self.use_mtf_filter = enabled
        self.mtf_strict_mode = strict
        logger.info(f"MTF mode: enabled={enabled}, strict={strict}")
    
    async def _run_tp_sl_monitor(self):
        """Monitor open signals for TP/SL hits using live price data."""
        logger.info("Starting TP/SL monitoring loop...")
        
        while self.is_running:
            try:
                # Get all open signals
                open_signals = list(self.signal_logger.open_signals.values())
                
                if not open_signals:
                    await asyncio.sleep(5)  # Check every 5 seconds when no signals
                    continue
                
                # Get unique symbols to check
                symbols = list(set(sig.symbol for sig in open_signals))
                
                # Fetch live prices for all symbols
                prices = await self._fetch_live_prices(symbols)
                
                if not prices:
                    await asyncio.sleep(5)
                    continue
                
                # Check each open signal
                for signal in open_signals:
                    if signal.symbol not in prices:
                        continue
                    
                    current_price = prices[signal.symbol]
                    
                    # Calculate current PnL
                    if signal.direction == 'BUY':
                        pnl_percent = ((current_price - signal.entry) / signal.entry) * 100
                        hit_tp = current_price >= signal.tp
                        hit_sl = current_price <= signal.sl
                    else:
                        pnl_percent = ((signal.entry - current_price) / signal.entry) * 100
                        hit_tp = current_price <= signal.tp
                        hit_sl = current_price >= signal.sl
                    
                    # Update MFE/MAE tracking
                    self.signal_logger.update_signal_price(signal.symbol, current_price)
                    
                    # Check for TP hit
                    if hit_tp:
                        logger.info(f"TP HIT: {signal.symbol} at {current_price}")
                        
                        # Close in signal logger
                        self.signal_logger.close_signal(
                            signal.signal_id,
                            current_price,
                            'win',
                            hit_tp=True
                        )
                        
                        # Close in risk engine
                        self.risk_engine.close_position(signal.symbol, current_price, is_win=True)
                        
                        # Send Telegram notification
                        await self.telegram_sender.send_tp_hit(
                            symbol=signal.symbol,
                            direction=signal.direction,
                            entry=signal.entry,
                            tp=signal.tp,
                            exit_price=current_price,
                            pnl_percent=pnl_percent,
                            position_size=signal.position_size
                        )
                    
                    # Check for SL hit
                    elif hit_sl:
                        logger.info(f"SL HIT: {signal.symbol} at {current_price}")
                        
                        # Close in signal logger
                        self.signal_logger.close_signal(
                            signal.signal_id,
                            current_price,
                            'loss',
                            hit_sl=True
                        )
                        
                        # Close in risk engine
                        self.risk_engine.close_position(signal.symbol, current_price, is_win=False)
                        
                        # Send Telegram notification
                        await self.telegram_sender.send_sl_hit(
                            symbol=signal.symbol,
                            direction=signal.direction,
                            entry=signal.entry,
                            sl=signal.sl,
                            exit_price=current_price,
                            pnl_percent=pnl_percent,
                            position_size=signal.position_size
                        )
                
                # Check every 2 seconds for quick TP/SL detection
                await asyncio.sleep(2)
                
            except Exception as e:
                logger.error(f"Error in TP/SL monitor: {e}")
                await asyncio.sleep(5)
    
    async def _fetch_live_prices(self, symbols: List[str]) -> Dict[str, float]:
        """Fetch live prices from Binance for multiple symbols."""
        prices = {}
        
        try:
            url = f"{BINANCE_REST_URL}/fapi/v1/ticker/price"
            
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        for item in data:
                            symbol = item["symbol"]
                            if symbol in symbols:
                                prices[symbol] = float(item["price"])
                    else:
                        logger.debug(f"Price fetch returned status {response.status}")
        except asyncio.TimeoutError:
            logger.debug("Price fetch timeout - will retry next cycle")
        except aiohttp.ClientError as e:
            logger.debug(f"Price fetch network error: {e}")
        except Exception as e:
            logger.error(f"Error fetching live prices: {e}")
        
        return prices
