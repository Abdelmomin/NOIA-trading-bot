"""
Market Session Module - Detects market sessions and liquidity conditions.
Helps avoid trading during low liquidity periods.
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Optional, Tuple
from enum import Enum

logger = logging.getLogger(__name__)


class MarketSession(Enum):
    """Trading sessions."""
    ASIA = "asia"
    EUROPE = "europe"
    US = "us"
    OVERLAP_ASIA_EUROPE = "asia_europe_overlap"
    OVERLAP_EUROPE_US = "europe_us_overlap"
    OFF_HOURS = "off_hours"


class LiquidityLevel(Enum):
    """Liquidity classification."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    VERY_LOW = "very_low"


# Session times in UTC
SESSION_TIMES = {
    MarketSession.ASIA: (0, 9),      # 00:00 - 09:00 UTC (Tokyo/Singapore)
    MarketSession.EUROPE: (7, 16),   # 07:00 - 16:00 UTC (London)
    MarketSession.US: (13, 22),      # 13:00 - 22:00 UTC (New York)
}

# Overlap periods (highest liquidity)
OVERLAP_TIMES = {
    MarketSession.OVERLAP_ASIA_EUROPE: (7, 9),   # 07:00 - 09:00 UTC
    MarketSession.OVERLAP_EUROPE_US: (13, 16),   # 13:00 - 16:00 UTC
}

# Weekend hours (Sat 00:00 - Sun 24:00 UTC) - lower crypto liquidity
WEEKEND_REDUCED_LIQUIDITY = True


class MarketSessionDetector:
    """
    Detects current market session and liquidity conditions.
    Crypto markets are 24/7 but liquidity varies by session.
    """
    
    def __init__(self):
        # Volume thresholds relative to average
        self.low_volume_threshold = 0.5    # Below 50% average
        self.high_volume_threshold = 1.5   # Above 150% average
        
        # Hours to avoid (optional)
        self.avoid_hours_utc = []  # Can configure specific hours to avoid
    
    def get_current_session(self) -> Tuple[MarketSession, LiquidityLevel]:
        """Get current market session and expected liquidity level."""
        now = datetime.now(timezone.utc)
        hour = now.hour
        weekday = now.weekday()  # 0 = Monday, 6 = Sunday
        
        # Check weekend
        is_weekend = weekday >= 5  # Saturday or Sunday
        
        # Determine session
        session = self._get_session_for_hour(hour)
        
        # Determine liquidity level
        liquidity = self._get_liquidity_level(hour, is_weekend, session)
        
        return session, liquidity
    
    def _get_session_for_hour(self, hour: int) -> MarketSession:
        """Determine which session we're in based on hour."""
        # Check overlaps first (highest priority)
        for session, (start, end) in OVERLAP_TIMES.items():
            if start <= hour < end:
                return session
        
        # Check main sessions
        for session, (start, end) in SESSION_TIMES.items():
            if start <= hour < end:
                return session
        
        return MarketSession.OFF_HOURS
    
    def _get_liquidity_level(
        self,
        hour: int,
        is_weekend: bool,
        session: MarketSession
    ) -> LiquidityLevel:
        """Determine expected liquidity level."""
        # Overlaps have highest liquidity
        if session in [MarketSession.OVERLAP_ASIA_EUROPE, MarketSession.OVERLAP_EUROPE_US]:
            return LiquidityLevel.LOW if is_weekend else LiquidityLevel.HIGH
        
        # Main US/Europe sessions have good liquidity
        if session in [MarketSession.US, MarketSession.EUROPE]:
            return LiquidityLevel.MEDIUM if is_weekend else LiquidityLevel.HIGH
        
        # Asia session has medium liquidity
        if session == MarketSession.ASIA:
            return LiquidityLevel.LOW if is_weekend else LiquidityLevel.MEDIUM
        
        # Off hours have low liquidity
        return LiquidityLevel.VERY_LOW if is_weekend else LiquidityLevel.LOW
    
    def should_trade(
        self,
        current_volume_ratio: float = 1.0,
        strict_mode: bool = False
    ) -> Tuple[bool, str]:
        """
        Determine if we should trade based on current conditions.
        
        Args:
            current_volume_ratio: Current volume vs average (1.0 = average)
            strict_mode: If True, avoid low liquidity sessions entirely
            
        Returns:
            Tuple of (should_trade, reason)
        """
        session, liquidity = self.get_current_session()
        now = datetime.now(timezone.utc)
        
        # Check if in avoid hours
        if now.hour in self.avoid_hours_utc:
            return False, f"Hour {now.hour} UTC is in avoid list"
        
        # Check volume
        if current_volume_ratio < self.low_volume_threshold:
            return False, f"Volume too low ({current_volume_ratio:.1%} of average)"
        
        # In strict mode, avoid low liquidity sessions
        if strict_mode:
            if liquidity in [LiquidityLevel.LOW, LiquidityLevel.VERY_LOW]:
                return False, f"Low liquidity session ({session.value})"
        
        # Very low liquidity is always avoided
        if liquidity == LiquidityLevel.VERY_LOW:
            return False, f"Very low liquidity ({session.value})"
        
        return True, f"Trading allowed ({session.value}, {liquidity.value} liquidity)"
    
    def get_session_info(self) -> Dict:
        """Get detailed session information."""
        session, liquidity = self.get_current_session()
        now = datetime.now(timezone.utc)
        
        # Calculate time until next high liquidity period
        next_high_liquidity = self._get_next_high_liquidity_time(now)
        time_until_high = next_high_liquidity - now if next_high_liquidity else None
        
        return {
            "current_session": session.value,
            "liquidity_level": liquidity.value,
            "utc_hour": now.hour,
            "is_weekend": now.weekday() >= 5,
            "next_high_liquidity_utc": next_high_liquidity.isoformat() if next_high_liquidity else None,
            "time_until_high_liquidity": str(time_until_high) if time_until_high else None
        }
    
    def _get_next_high_liquidity_time(self, now: datetime) -> Optional[datetime]:
        """Get the next high liquidity period start time."""
        # Europe/US overlap starts at 13:00 UTC
        # Asia/Europe overlap starts at 07:00 UTC
        
        overlap_starts = [7, 13]  # UTC hours when overlaps start
        
        for hour in overlap_starts:
            if now.hour < hour:
                return now.replace(hour=hour, minute=0, second=0, microsecond=0)
        
        # Next day
        next_day = now + timedelta(days=1)
        return next_day.replace(hour=7, minute=0, second=0, microsecond=0)
    
    def get_recommended_position_size_multiplier(self) -> float:
        """
        Get recommended position size multiplier based on session.
        Lower multiplier = smaller positions during low liquidity.
        """
        _, liquidity = self.get_current_session()
        
        multipliers = {
            LiquidityLevel.HIGH: 1.0,
            LiquidityLevel.MEDIUM: 0.75,
            LiquidityLevel.LOW: 0.5,
            LiquidityLevel.VERY_LOW: 0.25
        }
        
        return multipliers.get(liquidity, 0.5)


# Singleton instance
_session_detector: Optional[MarketSessionDetector] = None


def get_session_detector() -> MarketSessionDetector:
    """Get the global session detector instance."""
    global _session_detector
    if _session_detector is None:
        _session_detector = MarketSessionDetector()
    return _session_detector
