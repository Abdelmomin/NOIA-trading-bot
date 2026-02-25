"""
Risk Management Engine - Enforces trading risk rules.
Calculates position sizes, checks exposure limits, manages loss tracking.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from app.config import (
    MAX_RISK_PER_TRADE,
    MAX_TOTAL_EXPOSURE,
    MAX_CONCURRENT_POSITIONS,
    CONSECUTIVE_LOSS_LIMIT,
    COOLDOWN_MINUTES,
    ATR_VOLATILITY_MULTIPLIER,
    LIQUIDATION_SAFETY_BUFFER,
    FUNDING_RATE_EXTREME
)
from app.meta_decision_agent import FinalSignal
from app.market_session import get_session_detector, LiquidityLevel

logger = logging.getLogger(__name__)


@dataclass
class Position:
    """Represents an open position."""
    symbol: str
    direction: str
    entry: float
    sl: float
    tp: float
    size: float
    risk_amount: float
    opened_at: datetime
    
    def calculate_pnl(self, current_price: float) -> float:
        """Calculate unrealized PnL."""
        if self.direction == "BUY":
            return (current_price - self.entry) * self.size
        else:
            return (self.entry - current_price) * self.size


@dataclass
class RiskState:
    """Tracks the current risk state."""
    account_balance: float = 10000.0  # Default balance
    open_positions: Dict[str, Position] = field(default_factory=dict)
    consecutive_losses: int = 0
    last_loss_time: Optional[datetime] = None
    cooldown_until: Optional[datetime] = None
    total_exposure: float = 0.0
    daily_pnl: float = 0.0
    signal_history: List[Dict] = field(default_factory=list)


@dataclass
class RiskCheckResult:
    """Result of a risk check."""
    is_allowed: bool
    adjusted_signal: Optional[FinalSignal] = None
    rejection_reason: Optional[str] = None
    position_size: float = 0.0
    suggested_leverage: int = 1
    risk_amount: float = 0.0


class RiskManagementEngine:
    """
    Enforces risk management rules across the system.
    """
    
    def __init__(self, account_balance: float = 10000.0):
        self.state = RiskState(account_balance=account_balance)
        self.max_risk_per_trade = MAX_RISK_PER_TRADE
        self.max_total_exposure = MAX_TOTAL_EXPOSURE
        self.max_positions = MAX_CONCURRENT_POSITIONS
        self.consecutive_loss_limit = CONSECUTIVE_LOSS_LIMIT
        self.cooldown_minutes = COOLDOWN_MINUTES
        
        # Market session detector for liquidity checks
        self.session_detector = get_session_detector()
    
    def check_signal(
        self,
        signal: FinalSignal,
        indicators: Dict
    ) -> RiskCheckResult:
        """
        Check if a signal passes risk management rules.
        
        Args:
            signal: The trading signal to check
            indicators: Current market indicators
            
        Returns:
            RiskCheckResult with approval status and adjustments
        """
        if not signal.is_valid:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=signal.rejection_reason
            )
        
        # Check market session/liquidity
        volume_ratio = indicators.get("volume_ratio", 1.0)
        can_trade, session_reason = self.session_detector.should_trade(
            current_volume_ratio=volume_ratio,
            strict_mode=False  # Set True to avoid all low liquidity periods
        )
        if not can_trade:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Market session filter: {session_reason}"
            )
        
        # Check cooldown
        if self._is_in_cooldown():
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"In cooldown until {self.state.cooldown_until}"
            )
        
        # Check consecutive losses
        if self.state.consecutive_losses >= self.consecutive_loss_limit:
            self._start_cooldown()
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Hit {self.consecutive_loss_limit} consecutive losses, entering cooldown"
            )
        
        # Check max positions
        if len(self.state.open_positions) >= self.max_positions:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Max positions ({self.max_positions}) reached"
            )
        
        # Check if already have position in this symbol
        if signal.symbol in self.state.open_positions:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Already have open position in {signal.symbol}"
            )
        
        # Check extreme volatility
        atr = indicators.get("atr", 0)
        atr_avg = indicators.get("atr_avg", atr)
        if atr_avg > 0 and atr > atr_avg * 3:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Extreme volatility (ATR {atr:.2f} > 3x avg {atr_avg:.2f})"
            )
        
        # Check funding rate extremes
        funding_rate = indicators.get("funding_rate", 0)
        if abs(funding_rate) > FUNDING_RATE_EXTREME:
            if (funding_rate > 0 and signal.direction == "BUY") or \
               (funding_rate < 0 and signal.direction == "SELL"):
                return RiskCheckResult(
                    is_allowed=False,
                    rejection_reason=f"Funding rate extreme ({funding_rate*100:.4f}%) against position"
                )
        
        # Calculate position size and check exposure
        position_size, risk_amount = self._calculate_position_size(signal, indicators)
        
        # Check total exposure
        new_exposure = self.state.total_exposure + risk_amount
        max_exposure_amount = self.state.account_balance * self.max_total_exposure
        if new_exposure > max_exposure_amount:
            return RiskCheckResult(
                is_allowed=False,
                rejection_reason=f"Would exceed max exposure ({new_exposure:.2f} > {max_exposure_amount:.2f})"
            )
        
        # Calculate suggested leverage
        suggested_leverage = self._calculate_leverage(signal, indicators)
        
        # Adjust position size if volatility is elevated
        if atr_avg > 0 and atr > atr_avg * ATR_VOLATILITY_MULTIPLIER:
            position_size *= 0.5
            risk_amount *= 0.5
            logger.info(f"Reduced position size due to elevated ATR")
        
        # Adjust position size based on market session/liquidity
        session_multiplier = self.session_detector.get_recommended_position_size_multiplier()
        if session_multiplier < 1.0:
            position_size *= session_multiplier
            risk_amount *= session_multiplier
            logger.info(f"Adjusted position size for liquidity ({session_multiplier:.0%})")
        
        # Update signal with adjusted risk
        adjusted_signal = FinalSignal(
            symbol=signal.symbol,
            direction=signal.direction,
            entry=signal.entry,
            sl=signal.sl,
            tp=signal.tp,
            confidence=signal.confidence,
            risk_percent=risk_amount / self.state.account_balance,
            reasoning=signal.reasoning,
            agent_votes=signal.agent_votes,
            is_valid=True
        )
        
        return RiskCheckResult(
            is_allowed=True,
            adjusted_signal=adjusted_signal,
            position_size=position_size,
            suggested_leverage=suggested_leverage,
            risk_amount=risk_amount
        )
    
    def _calculate_position_size(
        self,
        signal: FinalSignal,
        indicators: Dict
    ) -> tuple:
        """Calculate position size based on risk parameters."""
        # Risk amount in account currency
        risk_amount = self.state.account_balance * self.max_risk_per_trade
        
        # Stop loss distance
        if signal.direction == "BUY":
            sl_distance = signal.entry - signal.sl
        else:
            sl_distance = signal.sl - signal.entry
        
        if sl_distance <= 0:
            return 0.0, 0.0
        
        # Position size = Risk Amount / SL Distance
        position_size = risk_amount / sl_distance
        
        return position_size, risk_amount
    
    def _calculate_leverage(
        self,
        signal: FinalSignal,
        indicators: Dict
    ) -> int:
        """Calculate suggested leverage with safety buffer."""
        # SL distance as percentage
        if signal.direction == "BUY":
            sl_pct = (signal.entry - signal.sl) / signal.entry
        else:
            sl_pct = (signal.sl - signal.entry) / signal.entry
        
        if sl_pct <= 0:
            return 1
        
        # Liquidation should be at least 3x SL distance
        # For a long: Liquidation price = Entry * (1 - 1/Leverage)
        # We want: Entry - Liquidation >= 3 * (Entry - SL)
        # So: 1/Leverage >= 3 * sl_pct
        # Leverage <= 1 / (3 * sl_pct)
        
        max_leverage = int(1 / (LIQUIDATION_SAFETY_BUFFER * sl_pct))
        
        # Cap at 20x maximum
        suggested_leverage = min(max(1, max_leverage), 20)
        
        return suggested_leverage
    
    def _is_in_cooldown(self) -> bool:
        """Check if currently in cooldown period."""
        if self.state.cooldown_until is None:
            return False
        return datetime.now() < self.state.cooldown_until
    
    def _start_cooldown(self):
        """Start cooldown period."""
        self.state.cooldown_until = datetime.now() + timedelta(minutes=self.cooldown_minutes)
        logger.warning(f"Starting cooldown until {self.state.cooldown_until}")
    
    def open_position(self, signal: FinalSignal, position_size: float, risk_amount: float):
        """Record an opened position."""
        position = Position(
            symbol=signal.symbol,
            direction=signal.direction,
            entry=signal.entry,
            sl=signal.sl,
            tp=signal.tp,
            size=position_size,
            risk_amount=risk_amount,
            opened_at=datetime.now()
        )
        
        self.state.open_positions[signal.symbol] = position
        self.state.total_exposure += risk_amount
        
        # Record in history
        self.state.signal_history.append({
            "symbol": signal.symbol,
            "direction": signal.direction,
            "entry": signal.entry,
            "sl": signal.sl,
            "tp": signal.tp,
            "time": datetime.now().isoformat(),
            "status": "open"
        })
        
        logger.info(f"Opened position: {signal.symbol} {signal.direction} @ {signal.entry}")
    
    def close_position(self, symbol: str, exit_price: float, is_win: bool):
        """Record a closed position."""
        if symbol not in self.state.open_positions:
            return
        
        position = self.state.open_positions[symbol]
        pnl = position.calculate_pnl(exit_price)
        
        # Update state
        self.state.total_exposure -= position.risk_amount
        del self.state.open_positions[symbol]
        
        self.state.daily_pnl += pnl
        
        # Update consecutive losses
        if is_win:
            self.state.consecutive_losses = 0
        else:
            self.state.consecutive_losses += 1
            self.state.last_loss_time = datetime.now()
        
        logger.info(f"Closed position: {symbol} PnL: {pnl:.2f} (Win: {is_win})")
    
    def get_status(self) -> Dict:
        """Get current risk status."""
        return {
            "account_balance": self.state.account_balance,
            "total_exposure": self.state.total_exposure,
            "exposure_percent": self.state.total_exposure / self.state.account_balance * 100,
            "open_positions": len(self.state.open_positions),
            "max_positions": self.max_positions,
            "consecutive_losses": self.state.consecutive_losses,
            "in_cooldown": self._is_in_cooldown(),
            "cooldown_until": self.state.cooldown_until.isoformat() if self.state.cooldown_until else None,
            "daily_pnl": self.state.daily_pnl
        }
    
    def update_balance(self, new_balance: float):
        """Update account balance."""
        self.state.account_balance = new_balance
    
    def reset_daily_stats(self):
        """Reset daily statistics."""
        self.state.daily_pnl = 0.0
