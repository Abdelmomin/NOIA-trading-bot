"""
Signal Logger - Stores all signals, rejections, and market snapshots.
Includes performance tracking and analytics.
"""

import json
import logging
import os
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

from app.config import LOG_DIR, LOG_SIGNALS_FILE, LOG_REJECTED_FILE
from app.meta_decision_agent import FinalSignal
from app.risk_engine import RiskCheckResult

logger = logging.getLogger(__name__)


@dataclass
class SignalPerformance:
    """Tracks individual signal performance."""
    signal_id: str
    symbol: str
    direction: str
    entry: float
    sl: float
    tp: float
    opened_at: str
    timeframe: str = "1m"
    reasoning: str = ""
    position_size: float = 0.0
    closed_at: Optional[str] = None
    exit_price: Optional[float] = None
    result: Optional[str] = None  # 'win', 'loss', 'breakeven', 'open'
    pnl_percent: Optional[float] = None
    hit_tp: bool = False
    hit_sl: bool = False
    max_favorable: Optional[float] = None  # Maximum favorable excursion
    max_adverse: Optional[float] = None  # Maximum adverse excursion


class SignalLogger:
    """
    Logs all trading signals and system events.
    Tracks signal performance for analytics.
    """
    
    def __init__(self, log_dir: str = None):
        self.log_dir = log_dir or LOG_DIR
        self._ensure_log_dir()
        
        self.signals_file = os.path.join(self.log_dir, LOG_SIGNALS_FILE)
        self.rejected_file = os.path.join(self.log_dir, LOG_REJECTED_FILE)
        self.performance_file = os.path.join(self.log_dir, "performance.json")
        
        # In-memory tracking for open signals
        self.open_signals: Dict[str, SignalPerformance] = {}
        self._load_open_signals()
    
    def _ensure_log_dir(self):
        """Create log directory if it doesn't exist."""
        if not os.path.exists(self.log_dir):
            os.makedirs(self.log_dir)
            logger.info(f"Created log directory: {self.log_dir}")
    
    def _load_open_signals(self):
        """Load open signals from performance file."""
        try:
            if os.path.exists(self.performance_file):
                with open(self.performance_file, 'r') as f:
                    data = json.load(f)
                    for entry in data:
                        if entry.get('result') == 'open':
                            signal_id = entry.get('signal_id')
                            if signal_id:
                                self.open_signals[signal_id] = SignalPerformance(**entry)
        except Exception as e:
            logger.error(f"Failed to load open signals: {e}")
    
    def _generate_signal_id(self, symbol: str) -> str:
        """Generate unique signal ID."""
        return f"{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    def log_signal(
        self,
        signal: FinalSignal,
        risk_result: RiskCheckResult,
        market_snapshot: Dict,
        timeframe: str = "1m"
    ):
        """Log an approved trading signal."""
        signal_id = self._generate_signal_id(signal.symbol)
        
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "signal",
            "signal_id": signal_id,
            "signal": signal.to_dict(),
            "timeframe": timeframe,
            "risk": {
                "position_size": risk_result.position_size,
                "suggested_leverage": risk_result.suggested_leverage,
                "risk_amount": risk_result.risk_amount
            },
            "market_snapshot": self._sanitize_snapshot(market_snapshot)
        }
        
        self._append_to_file(self.signals_file, log_entry)
        
        # Track for performance
        perf = SignalPerformance(
            signal_id=signal_id,
            symbol=signal.symbol,
            direction=signal.direction,
            entry=signal.entry,
            sl=signal.sl,
            tp=signal.tp,
            opened_at=datetime.now().isoformat(),
            timeframe=timeframe,
            reasoning=signal.reasoning[:200] if signal.reasoning else "",
            position_size=risk_result.position_size,
            result='open'
        )
        self.open_signals[signal_id] = perf
        self._save_performance(perf)
        
        logger.info(f"Logged signal: {signal.symbol} {signal.direction} (ID: {signal_id})")
    
    def log_rejected_signal(
        self,
        signal: FinalSignal,
        rejection_reason: str,
        market_snapshot: Dict
    ):
        """Log a rejected signal."""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "rejected",
            "symbol": signal.symbol if signal else "unknown",
            "rejection_reason": rejection_reason,
            "agent_votes": signal.agent_votes if signal else {},
            "market_snapshot": self._sanitize_snapshot(market_snapshot)
        }
        
        self._append_to_file(self.rejected_file, log_entry)
        symbol_name = signal.symbol if signal else "unknown"
        logger.info(f"REJECTED [{symbol_name}]: {rejection_reason}")
    
    def log_agent_votes(
        self,
        symbol: str,
        agent_votes: Dict,
        final_action: str
    ):
        """Log agent voting breakdown."""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "agent_votes",
            "symbol": symbol,
            "votes": agent_votes,
            "final_action": final_action
        }
        
        self._append_to_file(self.signals_file, log_entry)
    
    def log_risk_calculation(
        self,
        symbol: str,
        calculation: Dict
    ):
        """Log risk calculation details."""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "type": "risk_calculation",
            "symbol": symbol,
            "calculation": calculation
        }
        
        self._append_to_file(self.signals_file, log_entry)
    
    def _sanitize_snapshot(self, snapshot: Dict) -> Dict:
        """Sanitize market snapshot for JSON serialization."""
        sanitized = {}
        for key, value in snapshot.items():
            if key == "candles":
                # Just include recent candle count, not full data
                sanitized["candle_count"] = len(value) if hasattr(value, '__len__') else 0
            elif isinstance(value, (int, float, str, bool)):
                sanitized[key] = value
            elif isinstance(value, datetime):
                sanitized[key] = value.isoformat()
            else:
                try:
                    sanitized[key] = str(value)
                except:
                    sanitized[key] = "unable_to_serialize"
        return sanitized
    
    def _append_to_file(self, filepath: str, entry: Dict):
        """Append entry to JSON log file."""
        try:
            # Read existing entries
            entries = []
            if os.path.exists(filepath):
                with open(filepath, 'r') as f:
                    try:
                        entries = json.load(f)
                    except json.JSONDecodeError:
                        entries = []
            
            # Append new entry
            entries.append(entry)
            
            # Keep only last 1000 entries
            if len(entries) > 1000:
                entries = entries[-1000:]
            
            # Write back
            with open(filepath, 'w') as f:
                json.dump(entries, f, indent=2, default=str)
                
        except Exception as e:
            logger.error(f"Failed to log to {filepath}: {e}")
    
    def get_recent_signals(self, count: int = 10) -> List[Dict]:
        """Get recent signals from log."""
        try:
            if os.path.exists(self.signals_file):
                with open(self.signals_file, 'r') as f:
                    entries = json.load(f)
                    signals = [e for e in entries if e.get("type") == "signal"]
                    return signals[-count:]
        except Exception as e:
            logger.error(f"Failed to read signals: {e}")
        return []
    
    def get_recent_rejected(self, count: int = 10) -> List[Dict]:
        """Get recent rejected signals from log."""
        try:
            if os.path.exists(self.rejected_file):
                with open(self.rejected_file, 'r') as f:
                    entries = json.load(f)
                    return entries[-count:]
        except Exception as e:
            logger.error(f"Failed to read rejected signals: {e}")
        return []
    
    def get_signal_stats(self) -> Dict:
        """Get statistics about logged signals."""
        stats = {
            "total_signals": 0,
            "total_rejected": 0,
            "signals_by_symbol": {},
            "signals_by_direction": {"BUY": 0, "SELL": 0}
        }
        
        try:
            # Count approved signals
            if os.path.exists(self.signals_file):
                with open(self.signals_file, 'r') as f:
                    entries = json.load(f)
                    for entry in entries:
                        if entry.get("type") == "signal":
                            stats["total_signals"] += 1
                            signal = entry.get("signal", {})
                            symbol = signal.get("symbol", "unknown")
                            direction = signal.get("direction", "unknown")
                            
                            stats["signals_by_symbol"][symbol] = \
                                stats["signals_by_symbol"].get(symbol, 0) + 1
                            
                            if direction in stats["signals_by_direction"]:
                                stats["signals_by_direction"][direction] += 1
            
            # Count rejected signals
            if os.path.exists(self.rejected_file):
                with open(self.rejected_file, 'r') as f:
                    entries = json.load(f)
                    stats["total_rejected"] = len(entries)
                    
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
        
        return stats
    
    def _save_performance(self, perf: SignalPerformance):
        """Save performance entry to file."""
        try:
            entries = []
            if os.path.exists(self.performance_file):
                with open(self.performance_file, 'r') as f:
                    try:
                        entries = json.load(f)
                    except json.JSONDecodeError:
                        entries = []
            
            # Update existing or append new
            found = False
            for i, entry in enumerate(entries):
                if entry.get('signal_id') == perf.signal_id:
                    entries[i] = asdict(perf)
                    found = True
                    break
            
            if not found:
                entries.append(asdict(perf))
            
            # Keep only last 500 entries
            if len(entries) > 500:
                entries = entries[-500:]
            
            with open(self.performance_file, 'w') as f:
                json.dump(entries, f, indent=2, default=str)
                
        except Exception as e:
            logger.error(f"Failed to save performance: {e}")
    
    def update_signal_price(self, symbol: str, current_price: float):
        """Update open signals with current price to track MFE/MAE."""
        for signal_id, perf in list(self.open_signals.items()):
            if perf.symbol == symbol and perf.result == 'open':
                # Calculate current movement
                if perf.direction == 'BUY':
                    move_pct = ((current_price - perf.entry) / perf.entry) * 100
                else:
                    move_pct = ((perf.entry - current_price) / perf.entry) * 100
                
                # Update MFE/MAE
                if move_pct > 0:
                    if perf.max_favorable is None or move_pct > perf.max_favorable:
                        perf.max_favorable = move_pct
                else:
                    if perf.max_adverse is None or abs(move_pct) > abs(perf.max_adverse):
                        perf.max_adverse = abs(move_pct)
                
                # Check if TP or SL hit
                if perf.direction == 'BUY':
                    if current_price >= perf.tp:
                        self.close_signal(signal_id, current_price, 'win', hit_tp=True)
                    elif current_price <= perf.sl:
                        self.close_signal(signal_id, current_price, 'loss', hit_sl=True)
                else:
                    if current_price <= perf.tp:
                        self.close_signal(signal_id, current_price, 'win', hit_tp=True)
                    elif current_price >= perf.sl:
                        self.close_signal(signal_id, current_price, 'loss', hit_sl=True)
    
    def close_signal(
        self,
        signal_id: str,
        exit_price: float,
        result: str,
        hit_tp: bool = False,
        hit_sl: bool = False
    ):
        """Close a signal and record performance."""
        if signal_id not in self.open_signals:
            logger.warning(f"Signal {signal_id} not found in open signals")
            return
        
        perf = self.open_signals[signal_id]
        perf.closed_at = datetime.now().isoformat()
        perf.exit_price = exit_price
        perf.result = result
        perf.hit_tp = hit_tp
        perf.hit_sl = hit_sl
        
        # Calculate PnL percentage
        if perf.direction == 'BUY':
            perf.pnl_percent = ((exit_price - perf.entry) / perf.entry) * 100
        else:
            perf.pnl_percent = ((perf.entry - exit_price) / perf.entry) * 100
        
        # Save and remove from open signals
        self._save_performance(perf)
        del self.open_signals[signal_id]
        
        logger.info(f"Closed signal {signal_id}: {result} ({perf.pnl_percent:.2f}%)")
    
    def get_performance_analytics(self) -> Dict:
        """Get comprehensive performance analytics."""
        analytics = {
            "total_signals": 0,
            "open_signals": len(self.open_signals),
            "closed_signals": 0,
            "wins": 0,
            "losses": 0,
            "breakeven": 0,
            "win_rate": 0.0,
            "avg_win_pct": 0.0,
            "avg_loss_pct": 0.0,
            "profit_factor": 0.0,
            "total_pnl_pct": 0.0,
            "avg_mfe": 0.0,
            "avg_mae": 0.0,
            "best_trade": None,
            "worst_trade": None,
            "by_symbol": {},
            "by_direction": {"BUY": {"count": 0, "wins": 0}, "SELL": {"count": 0, "wins": 0}},
            "recent_streak": 0  # Positive for wins, negative for losses
        }
        
        try:
            if not os.path.exists(self.performance_file):
                return analytics
            
            with open(self.performance_file, 'r') as f:
                entries = json.load(f)
            
            win_pnls = []
            loss_pnls = []
            mfes = []
            maes = []
            recent_results = []
            
            for entry in entries:
                analytics["total_signals"] += 1
                
                result = entry.get('result', 'open')
                pnl = entry.get('pnl_percent', 0)
                symbol = entry.get('symbol', 'unknown')
                direction = entry.get('direction', 'unknown')
                
                # Track by symbol
                if symbol not in analytics["by_symbol"]:
                    analytics["by_symbol"][symbol] = {"count": 0, "wins": 0, "total_pnl": 0}
                analytics["by_symbol"][symbol]["count"] += 1
                
                # Track by direction
                if direction in analytics["by_direction"]:
                    analytics["by_direction"][direction]["count"] += 1
                
                if result == 'open':
                    continue
                
                analytics["closed_signals"] += 1
                recent_results.append(result)
                
                if result == 'win':
                    analytics["wins"] += 1
                    if pnl:
                        win_pnls.append(pnl)
                    analytics["by_symbol"][symbol]["wins"] += 1
                    if direction in analytics["by_direction"]:
                        analytics["by_direction"][direction]["wins"] += 1
                elif result == 'loss':
                    analytics["losses"] += 1
                    if pnl:
                        loss_pnls.append(pnl)
                else:
                    analytics["breakeven"] += 1
                
                if pnl:
                    analytics["total_pnl_pct"] += pnl
                    analytics["by_symbol"][symbol]["total_pnl"] += pnl
                    
                    if analytics["best_trade"] is None or pnl > analytics["best_trade"]["pnl"]:
                        analytics["best_trade"] = {"symbol": symbol, "pnl": pnl}
                    if analytics["worst_trade"] is None or pnl < analytics["worst_trade"]["pnl"]:
                        analytics["worst_trade"] = {"symbol": symbol, "pnl": pnl}
                
                mfe = entry.get('max_favorable')
                mae = entry.get('max_adverse')
                if mfe is not None:
                    mfes.append(mfe)
                if mae is not None:
                    maes.append(mae)
            
            # Calculate statistics
            if analytics["closed_signals"] > 0:
                analytics["win_rate"] = analytics["wins"] / analytics["closed_signals"] * 100
            
            if win_pnls:
                analytics["avg_win_pct"] = sum(win_pnls) / len(win_pnls)
            
            if loss_pnls:
                analytics["avg_loss_pct"] = sum(loss_pnls) / len(loss_pnls)
            
            # Profit factor
            total_wins = sum(win_pnls) if win_pnls else 0
            total_losses = abs(sum(loss_pnls)) if loss_pnls else 0
            if total_losses > 0:
                analytics["profit_factor"] = total_wins / total_losses
            
            if mfes:
                analytics["avg_mfe"] = sum(mfes) / len(mfes)
            if maes:
                analytics["avg_mae"] = sum(maes) / len(maes)
            
            # Calculate recent streak
            if recent_results:
                streak = 0
                last_result = recent_results[-1]
                for result in reversed(recent_results):
                    if result == last_result:
                        if last_result == 'win':
                            streak += 1
                        elif last_result == 'loss':
                            streak -= 1
                    else:
                        break
                analytics["recent_streak"] = streak
                
        except Exception as e:
            logger.error(f"Failed to get performance analytics: {e}")
        
        return analytics
    
    def get_open_signals(self) -> List[Dict]:
        """Get list of open signals."""
        return [asdict(perf) for perf in self.open_signals.values()]


def setup_logging(level: int = logging.INFO):
    """Set up application-wide logging."""
    # Create logs directory
    if not os.path.exists(LOG_DIR):
        os.makedirs(LOG_DIR)
    
    # Configure root logger
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(os.path.join(LOG_DIR, 'app.log'))
        ]
    )
    
    # Set lower level for noisy libraries
    logging.getLogger('aiohttp').setLevel(logging.WARNING)
    logging.getLogger('asyncio').setLevel(logging.WARNING)
    
    logger.info("Logging initialized")
