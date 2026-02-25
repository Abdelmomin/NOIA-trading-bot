"""
Telegram Bot Module - Interactive commands for the signal engine.
Provides commands to check status, analyze symbols, and control the engine.
"""

import asyncio
import logging
from typing import Optional

import aiohttp
from telegram import Update, BotCommand
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters
)

from app.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, BINANCE_REST_URL

logger = logging.getLogger(__name__)


async def fetch_live_price(symbol: str) -> Optional[dict]:
    """Fetch live price data from Binance Futures API."""
    url = f"{BINANCE_REST_URL}/fapi/v1/ticker/price"
    params = {"symbol": symbol}
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=5) as response:
                if response.status == 200:
                    data = await response.json()
                    return {"price": float(data["price"]), "symbol": data["symbol"]}
    except Exception as e:
        logger.error(f"Error fetching live price for {symbol}: {e}")
    return None


async def fetch_live_ticker(symbol: str) -> Optional[dict]:
    """Fetch live 24h ticker data from Binance Futures API."""
    url = f"{BINANCE_REST_URL}/fapi/v1/ticker/24hr"
    params = {"symbol": symbol}
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=5) as response:
                if response.status == 200:
                    data = await response.json()
                    return {
                        "price": float(data["lastPrice"]),
                        "price_change": float(data["priceChange"]),
                        "price_change_pct": float(data["priceChangePercent"]),
                        "high_24h": float(data["highPrice"]),
                        "low_24h": float(data["lowPrice"]),
                        "volume_24h": float(data["volume"]),
                        "quote_volume_24h": float(data["quoteVolume"]),
                    }
    except Exception as e:
        logger.error(f"Error fetching live ticker for {symbol}: {e}")
    return None


class TelegramBotHandler:
    """
    Handles Telegram bot commands and interactions.
    Integrates with the signal engine orchestrator.
    """
    
    def __init__(self, orchestrator=None):
        self.orchestrator = orchestrator
        self.application: Optional[Application] = None
        self.bot_token = TELEGRAM_BOT_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID
        self.authorized_users = set()
        
        if self.chat_id:
            self.authorized_users.add(int(self.chat_id))
    
    def set_orchestrator(self, orchestrator):
        """Set the orchestrator reference."""
        self.orchestrator = orchestrator
    
    async def initialize(self):
        """Initialize the Telegram bot application."""
        if not self.bot_token:
            logger.warning("Telegram bot token not configured")
            return False
        
        try:
            self.application = ApplicationBuilder().token(self.bot_token).build()
            
            # Register command handlers
            self.application.add_handler(CommandHandler("start", self.cmd_start))
            self.application.add_handler(CommandHandler("help", self.cmd_help))
            self.application.add_handler(CommandHandler("status", self.cmd_status))
            self.application.add_handler(CommandHandler("symbols", self.cmd_symbols))
            self.application.add_handler(CommandHandler("analyze", self.cmd_analyze))
            self.application.add_handler(CommandHandler("risk", self.cmd_risk))
            self.application.add_handler(CommandHandler("signals", self.cmd_signals))
            self.application.add_handler(CommandHandler("market", self.cmd_market))
            self.application.add_handler(CommandHandler("performance", self.cmd_performance))
            self.application.add_handler(CommandHandler("pause", self.cmd_pause))
            self.application.add_handler(CommandHandler("resume", self.cmd_resume))
            self.application.add_handler(CommandHandler("mtf", self.cmd_mtf))
            
            # Set bot commands menu
            await self.application.bot.set_my_commands([
                BotCommand("start", "Start the bot"),
                BotCommand("help", "Show available commands"),
                BotCommand("status", "Get engine status"),
                BotCommand("symbols", "List tracked symbols"),
                BotCommand("analyze", "Analyze a symbol (e.g., /analyze BTCUSDT)"),
                BotCommand("risk", "Show risk management status"),
                BotCommand("signals", "Show recent signals"),
                BotCommand("market", "Get market data for a symbol"),
                BotCommand("performance", "Show signal performance analytics"),
                BotCommand("pause", "Pause signal generation"),
                BotCommand("resume", "Resume signal generation"),
                BotCommand("mtf", "Multi-timeframe analysis (e.g., /mtf BTCUSDT)")
            ])
            
            logger.info("Telegram bot initialized successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize Telegram bot: {e}")
            return False
    
    async def start(self):
        """Start the bot polling."""
        if not self.application:
            await self.initialize()
        
        if self.application:
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling()
            logger.info("Telegram bot started polling")
    
    async def stop(self):
        """Stop the bot."""
        if self.application:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
            logger.info("Telegram bot stopped")
    
    def _is_authorized(self, update: Update) -> bool:
        """Check if user is authorized."""
        if not self.authorized_users:
            return True  # No restrictions if no users configured
        return update.effective_user.id in self.authorized_users
    
    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        welcome_message = """
<b>Crypto Futures Signal Engine</b>

Welcome to the production-grade crypto futures signal bot.

<b>Features:</b>
- Multi-agent signal analysis
- Real-time Binance Futures data
- Risk management system
- Automatic signal delivery

Use /help to see available commands.
"""
        await update.message.reply_text(welcome_message, parse_mode="HTML")
    
    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        help_message = """
<b>Available Commands</b>

<b>General:</b>
/start - Start the bot
/help - Show this help message
/status - Get engine status

<b>Market Data:</b>
/symbols - List all tracked symbols
/market SYMBOL - Get market data (e.g., /market BTCUSDT)

<b>Analysis:</b>
/analyze SYMBOL - Analyze a symbol (e.g., /analyze BTCUSDT)
/mtf SYMBOL - Multi-timeframe analysis (e.g., /mtf BTCUSDT)
/signals - Show recent signals
/performance - Show signal performance analytics

<b>Risk Management:</b>
/risk - Show risk management status

<b>Control:</b>
/pause - Pause signal generation
/resume - Resume signal generation

<b>Note:</b> Signals are sent automatically when conditions are met.
"""
        await update.message.reply_text(help_message, parse_mode="HTML")
    
    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            status = self.orchestrator.get_status()
            risk_status = status.get("risk_status", {})
            
            message = f"""
<b>Engine Status</b>

<b>System:</b>
Running: {'Yes' if status['is_running'] else 'No'}
Paused: {'Yes' if status.get('is_paused', False) else 'No'}
Tracked Symbols: {status['tracked_symbols']}

<b>MTF Analysis:</b>
Enabled: {'Yes' if status.get('mtf_enabled', False) else 'No'}
Strict Mode: {'Yes' if status.get('mtf_strict_mode', False) else 'No'}

<b>Risk Status:</b>
Balance: ${risk_status.get('account_balance', 0):.2f}
Exposure: {risk_status.get('exposure_percent', 0):.1f}%
Open Positions: {risk_status.get('open_positions', 0)}/{risk_status.get('max_positions', 3)}
Consecutive Losses: {risk_status.get('consecutive_losses', 0)}
In Cooldown: {'Yes' if risk_status.get('in_cooldown', False) else 'No'}

<b>Signal Stats:</b>
Total Signals: {status.get('signal_stats', {}).get('total_signals', 0)}
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting status: {e}")
            await update.message.reply_text(f"Error getting status: {e}")
    
    async def cmd_symbols(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /symbols command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            symbols = self.orchestrator.market_engine.top_symbols
            
            # Format in columns
            symbol_list = "\n".join([
                f"  {i+1}. {symbol}" 
                for i, symbol in enumerate(symbols)
            ])
            
            message = f"""
<b>Tracked Symbols ({len(symbols)})</b>

<code>{symbol_list}</code>

Use /analyze SYMBOL to analyze a specific symbol.
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting symbols: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_analyze(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /analyze command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        if not context.args:
            await update.message.reply_text(
                "Please specify a symbol. Example: /analyze BTCUSDT"
            )
            return
        
        symbol = context.args[0].upper()
        
        # Send "analyzing" message
        await update.message.reply_text(f"Analyzing {symbol}...")
        
        try:
            signal = await self.orchestrator.manual_analysis(symbol)
            
            if not signal:
                await update.message.reply_text(
                    f"Symbol {symbol} not found or not enough data."
                )
                return
            
            # Format the signal
            if signal.is_valid:
                direction_emoji = "" if signal.direction == "BUY" else ""
                
                # Calculate percentages
                if signal.direction == "BUY":
                    sl_pct = ((signal.entry - signal.sl) / signal.entry) * 100
                    tp_pct = ((signal.tp - signal.entry) / signal.entry) * 100
                else:
                    sl_pct = ((signal.sl - signal.entry) / signal.entry) * 100
                    tp_pct = ((signal.entry - signal.tp) / signal.entry) * 100
                
                risk_reward = tp_pct / sl_pct if sl_pct > 0 else 0
                
                # Agent breakdown
                agent_breakdown = "\n".join([
                    f"  {agent}: {vote['action']} ({vote['confidence']:.0%})"
                    for agent, vote in signal.agent_votes.items()
                ])
                
                message = f"""
<b>Analysis: {symbol}</b>

<b>Direction:</b> {direction_emoji} {signal.direction}
<b>Confidence:</b> {signal.confidence:.0%}

<b>Levels:</b>
Entry: <code>{signal.entry:.6f}</code>
Stop Loss: <code>{signal.sl:.6f}</code> (-{sl_pct:.2f}%)
Take Profit: <code>{signal.tp:.6f}</code> (+{tp_pct:.2f}%)
R:R: {risk_reward:.2f}

<b>Agent Votes:</b>
<code>{agent_breakdown}</code>

<b>Reasoning:</b>
<i>{signal.reasoning[:300]}...</i>
"""
            else:
                message = f"""
<b>Analysis: {symbol}</b>

<b>Result:</b> No Signal

<b>Reason:</b> {signal.rejection_reason or 'Low confidence / conflicting signals'}

<b>Agent Votes:</b>
"""
                if signal.agent_votes:
                    for agent, vote in signal.agent_votes.items():
                        message += f"  {agent}: {vote['action']} ({vote['confidence']:.0%})\n"
            
            await update.message.reply_text(message, parse_mode="HTML")
            
        except Exception as e:
            logger.error(f"Error analyzing {symbol}: {e}")
            await update.message.reply_text(f"Error analyzing {symbol}: {e}")
    
    async def cmd_risk(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /risk command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            risk_status = self.orchestrator.risk_engine.get_status()
            
            # Open positions info
            positions_info = ""
            for symbol, pos in self.orchestrator.risk_engine.state.open_positions.items():
                positions_info += f"\n  {symbol}: {pos.direction} @ {pos.entry:.6f}"
            
            if not positions_info:
                positions_info = "\n  None"
            
            message = f"""
<b>Risk Management Status</b>

<b>Account:</b>
Balance: ${risk_status['account_balance']:.2f}
Total Exposure: ${risk_status['total_exposure']:.2f}
Exposure %: {risk_status['exposure_percent']:.1f}%

<b>Position Limits:</b>
Open Positions: {risk_status['open_positions']}/{risk_status['max_positions']}
{positions_info}

<b>Loss Tracking:</b>
Consecutive Losses: {risk_status['consecutive_losses']}
In Cooldown: {'Yes' if risk_status['in_cooldown'] else 'No'}
{f"Cooldown Until: {risk_status['cooldown_until']}" if risk_status['cooldown_until'] else ""}

<b>Daily Stats:</b>
Daily P&L: ${risk_status['daily_pnl']:.2f}
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting risk status: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_signals(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /signals command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            recent_signals = self.orchestrator.signal_logger.get_recent_signals(5)
            
            if not recent_signals:
                await update.message.reply_text("📭 No recent signals.")
                return
            
            message = f"""
{'═' * 32}
📊 <b>RECENT SIGNALS</b> 📊
{'═' * 32}
"""
            
            for i, log_entry in enumerate(recent_signals, 1):
                # Signal data is nested inside 'signal' key
                sig = log_entry.get('signal', {})
                risk_info = log_entry.get('risk', {})
                timestamp = log_entry.get('timestamp', 'N/A')
                timeframe = log_entry.get('timeframe', '1m')
                
                direction = sig.get('direction', 'N/A')
                symbol = sig.get('symbol', 'N/A')
                entry = sig.get('entry', 0)
                sl = sig.get('sl', 0)
                tp = sig.get('tp', 0)
                confidence = sig.get('confidence', 0)
                reasoning = sig.get('reasoning', '')[:150]
                
                # Direction emoji and styling
                if direction == 'BUY':
                    direction_emoji = "🟢"
                    direction_text = "LONG"
                elif direction == 'SELL':
                    direction_emoji = "🔴"
                    direction_text = "SHORT"
                else:
                    direction_emoji = "⚪"
                    direction_text = direction
                
                # Confidence emoji
                if confidence >= 0.85:
                    conf_emoji = "🔥🔥🔥"
                elif confidence >= 0.80:
                    conf_emoji = "🔥🔥"
                elif confidence >= 0.75:
                    conf_emoji = "🔥"
                else:
                    conf_emoji = "⚡"
                
                # Calculate SL/TP percentages
                if entry > 0 and sl > 0 and tp > 0:
                    if direction == 'BUY':
                        sl_pct = ((entry - sl) / entry) * 100
                        tp_pct = ((tp - entry) / entry) * 100
                    else:
                        sl_pct = ((sl - entry) / entry) * 100
                        tp_pct = ((entry - tp) / entry) * 100
                    rr_ratio = tp_pct / sl_pct if sl_pct > 0 else 0
                else:
                    sl_pct = 0
                    tp_pct = 0
                    rr_ratio = 0
                
                # Get risk info
                position_size = risk_info.get('position_size', 0)
                leverage = risk_info.get('suggested_leverage', 0)
                
                # Format time nicely
                time_str = timestamp[:16].replace('T', ' ') if len(timestamp) > 16 else timestamp
                
                message += f"""
{'─' * 32}
{direction_emoji} <b>#{i} {symbol}</b> │ <b>{direction_text}</b>
{'─' * 32}
⏱ Timeframe: <b>{timeframe.upper()}</b>
🎯 Confidence: <b>{confidence:.0%}</b> {conf_emoji}

📊 <b>Levels:</b>
▫️ Entry: <code>{entry:.6f}</code>
🛑 SL: <code>{sl:.6f}</code> <b>(-{sl_pct:.2f}%)</b>
🎯 TP: <code>{tp:.6f}</code> <b>(+{tp_pct:.2f}%)</b>

⚖️ R:R: <b>{rr_ratio:.2f}</b> │ 💰 Size: <code>${position_size:.2f}</code>
⚡ Leverage: <b>{leverage}x</b>

💡 <i>{reasoning}{'...' if len(reasoning) >= 150 else ''}</i>

🕐 {time_str}
"""
            
            message += f"\n{'═' * 32}"
            
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting signals: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_market(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /market command - Fetches LIVE price from Binance."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        if not context.args:
            await update.message.reply_text(
                "Please specify a symbol. Example: /market BTCUSDT"
            )
            return
        
        symbol = context.args[0].upper()
        
        try:
            # Fetch LIVE price and 24h ticker from Binance API
            live_ticker = await fetch_live_ticker(symbol)
            
            if not live_ticker:
                await update.message.reply_text(f"Could not fetch live data for {symbol}. Symbol may not exist.")
                return
            
            live_price = live_ticker["price"]
            
            # Get cached state for indicators (if available)
            state = self.orchestrator.market_engine.get_market_state(symbol)
            
            # Calculate indicators if we have cached candle data
            indicators = {}
            if state and len(state.candles) > 0:
                indicators = self.orchestrator.indicator_engine.calculate_all(
                    state.candles,
                    state.funding_rate
                )
            
            # Format price change
            change_emoji = "" if live_ticker["price_change_pct"] >= 0 else ""
            change_sign = "+" if live_ticker["price_change_pct"] >= 0 else ""
            
            # Build message with LIVE data
            message = f"""
<b>Market Data: {symbol}</b>

<b>LIVE Price:</b> <code>{live_price:.6f}</code> {change_emoji}
<b>24h Change:</b> {change_sign}{live_ticker["price_change_pct"]:.2f}%
<b>24h High:</b> <code>{live_ticker["high_24h"]:.6f}</code>
<b>24h Low:</b> <code>{live_ticker["low_24h"]:.6f}</code>
<b>24h Volume:</b> {live_ticker["volume_24h"]:,.0f}
<b>24h Quote Vol:</b> ${live_ticker["quote_volume_24h"]:,.0f}
"""
            
            # Add funding rate and OI if we have state
            if state:
                message += f"""
<b>Funding Rate:</b> {state.funding_rate*100:.4f}%
<b>Open Interest:</b> {state.open_interest:,.2f}
"""
            
            # Add indicators if available
            if indicators:
                message += f"""
<b>Indicators:</b>
RSI(7): {indicators.get('rsi_7', 0):.1f}
RSI(14): {indicators.get('rsi_14', 0):.1f}
EMA(9): <code>{indicators.get('ema_9', 0):.6f}</code>
EMA(21): <code>{indicators.get('ema_21', 0):.6f}</code>
ATR(14): {indicators.get('atr', 0):.6f}
VWAP: <code>{indicators.get('vwap', 0):.6f}</code>
Volume Ratio: {indicators.get('volume_ratio', 0):.2f}x

<b>Trend:</b> {'Bullish' if indicators.get('ema_9', 0) > indicators.get('ema_21', 0) else 'Bearish'}
<b>RSI Status:</b> {'Overbought' if indicators.get('rsi_14', 50) > 70 else 'Oversold' if indicators.get('rsi_14', 50) < 30 else 'Neutral'}
"""
            
            # Add note about data freshness
            from datetime import datetime
            message += f"""
<i>Price fetched: {datetime.now().strftime('%H:%M:%S')}</i>
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting market data for {symbol}: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_performance(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /performance command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            analytics = self.orchestrator.signal_logger.get_performance_analytics()
            
            # Format streak
            streak = analytics.get('recent_streak', 0)
            if streak > 0:
                streak_str = f"{streak} wins"
            elif streak < 0:
                streak_str = f"{abs(streak)} losses"
            else:
                streak_str = "N/A"
            
            # Format best/worst trade
            best = analytics.get('best_trade')
            worst = analytics.get('worst_trade')
            best_str = f"{best['symbol']} +{best['pnl']:.2f}%" if best else "N/A"
            worst_str = f"{worst['symbol']} {worst['pnl']:.2f}%" if worst else "N/A"
            
            message = f"""
<b>Performance Analytics</b>

<b>Overview:</b>
Total Signals: {analytics['total_signals']}
Open Signals: {analytics['open_signals']}
Closed Signals: {analytics['closed_signals']}

<b>Win/Loss:</b>
Wins: {analytics['wins']}
Losses: {analytics['losses']}
Win Rate: {analytics['win_rate']:.1f}%
Recent Streak: {streak_str}

<b>P&L Statistics:</b>
Total P&L: {analytics['total_pnl_pct']:.2f}%
Avg Win: +{analytics['avg_win_pct']:.2f}%
Avg Loss: {analytics['avg_loss_pct']:.2f}%
Profit Factor: {analytics['profit_factor']:.2f}

<b>Trade Analysis:</b>
Avg MFE: {analytics['avg_mfe']:.2f}%
Avg MAE: {analytics['avg_mae']:.2f}%
Best Trade: {best_str}
Worst Trade: {worst_str}

<b>By Direction:</b>
LONG: {analytics['by_direction']['BUY']['count']} ({analytics['by_direction']['BUY']['wins']} wins)
SHORT: {analytics['by_direction']['SELL']['count']} ({analytics['by_direction']['SELL']['wins']} wins)
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error getting performance: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_pause(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /pause command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            if self.orchestrator.is_paused:
                await update.message.reply_text("Signal generation is already paused.")
                return
            
            self.orchestrator.pause()
            
            message = """
<b>Signal Generation Paused</b>

The signal engine has been paused. No new signals will be generated until you resume.

Use /resume to resume signal generation.
Use /status to check current status.
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error pausing engine: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_resume(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /resume command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        try:
            if not self.orchestrator.is_paused:
                await update.message.reply_text("Signal generation is already running.")
                return
            
            self.orchestrator.resume()
            
            message = """
<b>Signal Generation Resumed</b>

The signal engine is now active. Signals will be generated when conditions are met.

Use /pause to pause signal generation.
Use /status to check current status.
"""
            await update.message.reply_text(message, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Error resuming engine: {e}")
            await update.message.reply_text(f"Error: {e}")
    
    async def cmd_mtf(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /mtf command - Multi-timeframe analysis."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized access.")
            return
        
        if not self.orchestrator:
            await update.message.reply_text("Engine not connected.")
            return
        
        if not context.args:
            await update.message.reply_text(
                "Please specify a symbol. Example: /mtf BTCUSDT"
            )
            return
        
        symbol = context.args[0].upper()
        
        # Send "analyzing" message
        await update.message.reply_text(f"Running multi-timeframe analysis for {symbol}...")
        
        try:
            mtf_analysis = await self.orchestrator.get_mtf_analysis(symbol)
            
            if not mtf_analysis:
                await update.message.reply_text(
                    f"Symbol {symbol} not found or not enough data."
                )
                return
            
            # Format timeframe trends
            tf_trends = mtf_analysis.analysis_details.get('timeframe_trends', {})
            tf_momentum = mtf_analysis.analysis_details.get('timeframe_momentum', {})
            
            timeframe_breakdown = ""
            for tf in ['1m', '5m', '15m', '1h', '4h']:
                if tf in tf_trends:
                    trend = tf_trends[tf]
                    momentum = tf_momentum.get(tf, 'neutral')
                    trend_emoji = "" if trend == 'bullish' else "" if trend == 'bearish' else ""
                    timeframe_breakdown += f"  {tf.upper():>4}: {trend_emoji} {trend.capitalize()} ({momentum})\n"
            
            # Format support/resistance levels
            support_str = ", ".join([f"{s:.6f}" for s in mtf_analysis.support_levels[:3]]) or "None"
            resistance_str = ", ".join([f"{r:.6f}" for r in mtf_analysis.resistance_levels[:3]]) or "None"
            
            # Direction recommendation
            if mtf_analysis.recommended_direction:
                rec_emoji = "" if mtf_analysis.recommended_direction == 'BUY' else ""
                recommendation = f"{rec_emoji} {mtf_analysis.recommended_direction}"
            else:
                recommendation = "No clear direction"
            
            message = f"""
<b>Multi-Timeframe Analysis: {symbol}</b>

<b>Overall Trend:</b> {mtf_analysis.primary_trend.upper()}
<b>Trend Strength:</b> {mtf_analysis.trend_strength.capitalize()}
<b>Alignment:</b> {mtf_analysis.trend_alignment:.0%}
<b>Momentum Score:</b> {mtf_analysis.momentum_score:.2f}

<b>Higher TF Bias:</b> {mtf_analysis.higher_tf_bias.capitalize()}
<b>Recommendation:</b> {recommendation}
<b>Confidence Boost:</b> +{mtf_analysis.confidence_boost:.0%}

<b>Timeframe Breakdown:</b>
<code>{timeframe_breakdown}</code>

<b>Key Levels:</b>
Support: <code>{support_str}</code>
Resistance: <code>{resistance_str}</code>
Proximity to Key Level: {mtf_analysis.key_level_proximity:.2f}%

<b>MTF Mode:</b> {'Enabled' if self.orchestrator.use_mtf_filter else 'Disabled'}
<b>Strict Mode:</b> {'Yes' if self.orchestrator.mtf_strict_mode else 'No'}
"""
            await update.message.reply_text(message, parse_mode="HTML")
            
        except Exception as e:
            logger.error(f"Error in MTF analysis for {symbol}: {e}")
            await update.message.reply_text(f"Error: {e}")


# Standalone run function for backwards compatibility
def run_bot():
    """Run the bot standalone (without orchestrator)."""
    import asyncio
    
    async def main():
        handler = TelegramBotHandler()
        await handler.initialize()
        await handler.start()
        
        # Keep running
        while True:
            await asyncio.sleep(1)
    
    asyncio.run(main())


if __name__ == "__main__":
    run_bot()
