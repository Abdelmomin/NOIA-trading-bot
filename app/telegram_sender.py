"""
Telegram Signal Module - Sends trading signals to Telegram.
Formats signals with all required information.
"""

import asyncio
import logging
from typing import Dict, Optional
from datetime import datetime

from telegram import Bot
from telegram.error import TelegramError

from app.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, CANDLE_TIMEFRAME
from app.meta_decision_agent import FinalSignal
from app.risk_engine import RiskCheckResult

logger = logging.getLogger(__name__)


class TelegramSignalSender:
    """
    Sends formatted trading signals to Telegram.
    """
    
    def __init__(self, bot_token: str = None, chat_id: str = None):
        self.bot_token = bot_token or TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or TELEGRAM_CHAT_ID
        self.bot: Optional[Bot] = None
        
        # Track message IDs: symbol -> telegram message_id (for reply threading)
        self.signal_message_ids: Dict[str, int] = {}
        
        if self.bot_token:
            self.bot = Bot(token=self.bot_token)
            logger.info(f"Telegram sender initialized with chat_id: {self.chat_id}")
        else:
            logger.warning("Telegram sender: No bot token configured!")
    
    async def send_signal(
        self,
        signal: FinalSignal,
        risk_result: RiskCheckResult,
        timeframe: str = None
    ) -> bool:
        """
        Send a trading signal to Telegram.
        
        Args:
            signal: The final trading signal
            risk_result: Risk check result with position sizing
            timeframe: The timeframe used for analysis
            
        Returns:
            True if sent successfully
        """
        if not self.bot:
            logger.error("Cannot send signal - Telegram bot not initialized (no token?)")
            return False
        
        if not self.chat_id:
            logger.error("Cannot send signal - TELEGRAM_CHAT_ID not configured in .env")
            return False
        
        message = self._format_signal_message(signal, risk_result, timeframe)
        
        try:
            logger.info(f"📤 SENDING AUTOMATIC SIGNAL to Telegram chat {self.chat_id}")
            logger.info(f"   Symbol: {signal.symbol} | Direction: {signal.direction} | Confidence: {signal.confidence:.0%}")
            
            sent_message = await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode="HTML"
            )
            
            # Store message_id so TP/SL notifications can reply to this message
            self.signal_message_ids[signal.symbol] = sent_message.message_id
            
            logger.info(f"✅ SIGNAL SENT SUCCESSFULLY for {signal.symbol} (msg_id: {sent_message.message_id}) - Check your Telegram!")
            return True
        except TelegramError as e:
            logger.error(f"❌ TELEGRAM ERROR sending signal: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ UNEXPECTED ERROR sending to Telegram: {e}")
            return False
    
    def _format_signal_message(
        self,
        signal: FinalSignal,
        risk_result: RiskCheckResult,
        timeframe: str = None
    ) -> str:
        """Format signal into Telegram message with beautiful design."""
        
        tf = timeframe or CANDLE_TIMEFRAME
        
        # Direction styling
        if signal.direction == "BUY":
            direction_emoji = "🟢"
            direction_text = "LONG"
            header_emoji = "📈"
        else:
            direction_emoji = "🔴"
            direction_text = "SHORT"
            header_emoji = "📉"
        
        # Confidence indicator
        if signal.confidence >= 0.85:
            conf_emoji = "🔥🔥🔥"
            conf_text = "VERY HIGH"
        elif signal.confidence >= 0.80:
            conf_emoji = "🔥🔥"
            conf_text = "HIGH"
        elif signal.confidence >= 0.75:
            conf_emoji = "🔥"
            conf_text = "GOOD"
        else:
            conf_emoji = "⚡"
            conf_text = "MODERATE"
        
        # Calculate percentages
        if signal.direction == "BUY":
            sl_pct = ((signal.entry - signal.sl) / signal.entry) * 100
            tp_pct = ((signal.tp - signal.entry) / signal.entry) * 100
        else:
            sl_pct = ((signal.sl - signal.entry) / signal.entry) * 100
            tp_pct = ((signal.entry - signal.tp) / signal.entry) * 100
        
        risk_reward = tp_pct / sl_pct if sl_pct > 0 else 0
        
        # Agent breakdown with emojis
        agent_lines = []
        for agent, vote in signal.agent_votes.items():
            action = vote['action']
            conf = vote['confidence']
            if action == "BUY":
                action_emoji = "🟢"
            elif action == "SELL":
                action_emoji = "🔴"
            else:
                action_emoji = "⚪"
            agent_lines.append(f"    {action_emoji} {agent}: {action} ({conf:.0%})")
        agent_breakdown = "\n".join(agent_lines)
        
        # Format current time
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        message = f"""
{'═' * 35}
{header_emoji} <b>NEW SIGNAL ALERT</b> {header_emoji}
{'═' * 35}

{direction_emoji} <b>{signal.symbol}</b> │ <b>{direction_text}</b>
⏱ Timeframe: <b>{tf.upper()}</b>

{'─' * 35}
📊 <b>ENTRY LEVELS</b>
{'─' * 35}
▫️ Entry Price:  <code>{signal.entry:.8f}</code>
🛑 Stop Loss:    <code>{signal.sl:.8f}</code> <b>(-{sl_pct:.2f}%)</b>
🎯 Take Profit:  <code>{signal.tp:.8f}</code> <b>(+{tp_pct:.2f}%)</b>

{'─' * 35}
⚖️ <b>RISK MANAGEMENT</b>
{'─' * 35}
📐 Risk/Reward:     <b>{risk_reward:.2f}R</b>
💰 Position Size:   <code>${risk_result.position_size:.2f}</code>
⚡ Leverage:        <b>{risk_result.suggested_leverage}x</b>
📉 Risk Amount:     <code>${risk_result.risk_amount:.2f}</code>

{'─' * 35}
🎯 <b>CONFIDENCE</b>: {signal.confidence:.0%} {conf_emoji} ({conf_text})
{'─' * 35}

🤖 <b>AGENT ANALYSIS</b>
{agent_breakdown}

💡 <b>REASONING</b>
<i>{signal.reasoning[:400]}{'...' if len(signal.reasoning) > 400 else ''}</i>

{'═' * 35}
⏰ {current_time}
⚠️ <i>Not financial advice. Trade at your own risk.</i>
{'═' * 35}
"""
        return message.strip()
    
    async def send_tp_hit(
        self,
        symbol: str,
        direction: str,
        entry: float,
        tp: float,
        exit_price: float,
        pnl_percent: float,
        position_size: float = 0
    ) -> bool:
        """Send TP hit notification."""
        if not self.bot or not self.chat_id:
            logger.error("Cannot send TP notification - Telegram not configured")
            return False
        
        pnl_amount = position_size * (pnl_percent / 100) if position_size > 0 else 0
        
        message = f"""
{'═' * 35}
🎯✅ <b>TAKE PROFIT HIT!</b> 🎉
{'═' * 35}

💎 <b>{symbol}</b>
📈 Direction: <b>{'LONG' if direction == 'BUY' else 'SHORT'}</b>

{'─' * 35}
📊 <b>TRADE RESULT</b>
{'─' * 35}
▫️ Entry:      <code>{entry:.8f}</code>
🎯 TP Target:  <code>{tp:.8f}</code>
✅ Exit Price: <code>{exit_price:.8f}</code>

{'─' * 35}
💰 <b>PROFIT</b>
{'─' * 35}
📈 PnL: <b>+{pnl_percent:.2f}%</b> 🟢
💵 Amount: <code>+${pnl_amount:.2f}</code>

{'═' * 35}
🏆 <b>WINNER!</b> Great trade! 🚀
{'═' * 35}
"""
        
        try:
            logger.info(f"📤 SENDING TP HIT notification for {symbol}")
            
            # Reply to the original signal message if available
            reply_to = self.signal_message_ids.pop(symbol, None)
            
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML",
                reply_to_message_id=reply_to
            )
            logger.info(f"✅ TP HIT notification sent for {symbol} (reply_to: {reply_to})")
            return True
        except TelegramError as e:
            logger.error(f"❌ Failed to send TP hit notification: {e}")
            return False
    
    async def send_sl_hit(
        self,
        symbol: str,
        direction: str,
        entry: float,
        sl: float,
        exit_price: float,
        pnl_percent: float,
        position_size: float = 0
    ) -> bool:
        """Send SL hit notification."""
        if not self.bot or not self.chat_id:
            logger.error("Cannot send SL notification - Telegram not configured")
            return False
        
        pnl_amount = position_size * (pnl_percent / 100) if position_size > 0 else 0
        
        message = f"""
{'═' * 35}
🛑❌ <b>STOP LOSS HIT</b> 📉
{'═' * 35}

💔 <b>{symbol}</b>
📉 Direction: <b>{'LONG' if direction == 'BUY' else 'SHORT'}</b>

{'─' * 35}
📊 <b>TRADE RESULT</b>
{'─' * 35}
▫️ Entry:      <code>{entry:.8f}</code>
🛑 SL Target:  <code>{sl:.8f}</code>
❌ Exit Price: <code>{exit_price:.8f}</code>

{'─' * 35}
💸 <b>LOSS</b>
{'─' * 35}
📉 PnL: <b>{pnl_percent:.2f}%</b> 🔴
💵 Amount: <code>${pnl_amount:.2f}</code>

{'═' * 35}
📊 <i>Part of trading. Stay disciplined!</i>
{'═' * 35}
"""
        
        try:
            logger.info(f"📤 SENDING SL HIT notification for {symbol}")
            
            # Reply to the original signal message if available
            reply_to = self.signal_message_ids.pop(symbol, None)
            
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML",
                reply_to_message_id=reply_to
            )
            logger.info(f"✅ SL HIT notification sent for {symbol} (reply_to: {reply_to})")
            return True
        except TelegramError as e:
            logger.error(f"❌ Failed to send SL hit notification: {e}")
            return False
    
    async def send_trade_update(
        self,
        symbol: str,
        direction: str,
        entry: float,
        current_price: float,
        pnl_percent: float,
        tp: float,
        sl: float
    ) -> bool:
        """Send trade progress update."""
        if not self.bot or not self.chat_id:
            return False
        
        if pnl_percent >= 0:
            pnl_emoji = "🟢"
            pnl_sign = "+"
        else:
            pnl_emoji = "🔴"
            pnl_sign = ""
        
        # Calculate progress to TP/SL
        if direction == "BUY":
            tp_distance = ((tp - entry) / entry) * 100
            current_progress = ((current_price - entry) / entry) * 100
        else:
            tp_distance = ((entry - tp) / entry) * 100
            current_progress = ((entry - current_price) / entry) * 100
        
        progress_pct = (current_progress / tp_distance * 100) if tp_distance > 0 else 0
        progress_pct = max(0, min(100, progress_pct))
        
        # Progress bar
        filled = int(progress_pct / 10)
        progress_bar = "█" * filled + "░" * (10 - filled)
        
        message = f"""
📊 <b>TRADE UPDATE</b>

<b>{symbol}</b> │ {'LONG' if direction == 'BUY' else 'SHORT'}
Current: <code>{current_price:.8f}</code>

{pnl_emoji} PnL: <b>{pnl_sign}{pnl_percent:.2f}%</b>

Progress to TP:
[{progress_bar}] {progress_pct:.0f}%
"""
        
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML"
            )
            return True
        except TelegramError as e:
            logger.error(f"Failed to send trade update: {e}")
            return False
    
    async def send_rejected_signal(self, signal: FinalSignal) -> bool:
        """Send notification for rejected signals (optional)."""
        if not self.bot or not self.chat_id:
            return False
        
        message = f"""
⛔ <b>SIGNAL REJECTED</b>

<b>Symbol:</b> {signal.symbol}
<b>Reason:</b> {signal.rejection_reason}
"""
        
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML"
            )
            return True
        except TelegramError as e:
            logger.error(f"Failed to send rejection notice: {e}")
            return False
    
    async def send_status_update(self, status: dict) -> bool:
        """Send risk status update."""
        if not self.bot or not self.chat_id:
            return False
        
        message = f"""
📈 <b>STATUS UPDATE</b>

💰 Balance: <code>${status['account_balance']:.2f}</code>
📊 Exposure: <b>{status['exposure_percent']:.1f}%</b>
📂 Open Positions: <b>{status['open_positions']}/{status['max_positions']}</b>
💵 Daily P&L: <code>${status['daily_pnl']:.2f}</code>
📉 Consecutive Losses: {status['consecutive_losses']}
⏸ Cooldown: {'Yes ⚠️' if status['in_cooldown'] else 'No ✅'}
"""
        
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML"
            )
            return True
        except TelegramError as e:
            logger.error(f"Failed to send status update: {e}")
            return False
    
    async def send_error_alert(self, error_message: str) -> bool:
        """Send error alert."""
        if not self.bot or not self.chat_id:
            return False
        
        message = f"""
🚨 <b>ERROR ALERT</b>

{error_message}
"""
        
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML"
            )
            return True
        except TelegramError as e:
            logger.error(f"Failed to send error alert: {e}")
            return False
    
    async def send_startup_notification(self, symbols_count: int = 0) -> bool:
        """Send notification when the bot starts up."""
        if not self.bot or not self.chat_id:
            logger.warning("Cannot send startup notification - bot not configured")
            return False
        
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        message = f"""
{'═' * 35}
🚀 <b>SIGNAL ENGINE STARTED</b> 🚀
{'═' * 35}

✅ <b>Bot is now ONLINE and monitoring markets</b>

📊 Tracking: <b>{symbols_count}</b> symbols
⏱ Timeframe: <b>{CANDLE_TIMEFRAME.upper()}</b>
🎯 Min Confidence: <b>70%</b>
⚖️ Min R:R: <b>1.5</b>

{'─' * 35}
<b>AUTOMATIC NOTIFICATIONS:</b>
• 📈 New signals will appear automatically
• 🎯 TP hits will be notified instantly
• 🛑 SL hits will be notified instantly

<b>NO COMMANDS NEEDED</b> - Just wait for signals!
{'─' * 35}

<i>Use /help to see available commands</i>
<i>Use /status to check engine status</i>

⏰ Started: {current_time}
{'═' * 35}
"""
        
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message.strip(),
                parse_mode="HTML"
            )
            logger.info("Startup notification sent successfully")
            return True
        except TelegramError as e:
            logger.error(f"Failed to send startup notification: {e}")
            return False
