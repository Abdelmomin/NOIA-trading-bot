"""
Indicator Engine - Calculates all technical indicators.
Updates indicators in real-time as new candle data arrives.
"""

import logging
from typing import Dict, Optional

import pandas as pd
import numpy as np

from app.config import (
    RSI_PERIODS,
    EMA_FAST,
    EMA_SLOW,
    ATR_PERIOD,
    VWAP_PERIOD,
    VOLUME_SPIKE_MULTIPLIER
)

logger = logging.getLogger(__name__)


class IndicatorEngine:
    """
    Calculates technical indicators for market analysis.
    All indicators are computed on demand from candle data.
    """
    
    def __init__(self):
        pass
    
    def calculate_all(self, candles: pd.DataFrame, funding_rate: float = 0.0) -> Dict:
        """
        Calculate all indicators for given candle data.
        
        Args:
            candles: DataFrame with OHLCV data
            funding_rate: Current funding rate
            
        Returns:
            Dictionary containing all calculated indicators
        """
        if candles.empty or len(candles) < 30:
            logger.warning("Insufficient candle data for indicator calculation")
            return {}
        
        indicators = {}
        
        try:
            # RSI calculations
            for period in RSI_PERIODS:
                indicators[f"rsi_{period}"] = self.calculate_rsi(candles["close"], period)
            
            # EMA calculations
            indicators["ema_fast"] = self.calculate_ema(candles["close"], EMA_FAST)
            indicators["ema_slow"] = self.calculate_ema(candles["close"], EMA_SLOW)
            
            # VWAP
            indicators["vwap"] = self.calculate_vwap(candles)
            
            # ATR
            indicators["atr"] = self.calculate_atr(candles, ATR_PERIOD)
            indicators["atr_avg"] = self.calculate_atr_average(candles, ATR_PERIOD)
            
            # Volume analysis
            indicators["volume_avg"] = candles["volume"].rolling(window=20).mean().iloc[-1]
            indicators["volume_current"] = candles["volume"].iloc[-1]
            indicators["volume_spike"] = self.detect_volume_spike(candles)
            indicators["volume_ratio"] = indicators["volume_current"] / indicators["volume_avg"] if indicators["volume_avg"] > 0 else 1.0
            
            # Funding rate
            indicators["funding_rate"] = funding_rate
            
            # Trend analysis
            indicators["trend"] = self.determine_trend(indicators)
            
            # Support/Resistance levels
            indicators["support"], indicators["resistance"] = self.calculate_sr_levels(candles)
            
            # Price data
            indicators["current_price"] = candles["close"].iloc[-1]
            indicators["high_24h"] = candles["high"].tail(1440).max() if len(candles) >= 1440 else candles["high"].max()
            indicators["low_24h"] = candles["low"].tail(1440).min() if len(candles) >= 1440 else candles["low"].min()
            
            # Momentum
            indicators["momentum"] = self.calculate_momentum(candles)
            
            # Volatility
            indicators["volatility"] = self.calculate_volatility(candles)
            
        except Exception as e:
            logger.error(f"Error calculating indicators: {e}")
            return {}
        
        return indicators
    
    def calculate_rsi(self, prices: pd.Series, period: int) -> float:
        """Calculate Relative Strength Index."""
        delta = prices.diff()
        
        gain = delta.where(delta > 0, 0.0)
        loss = -delta.where(delta < 0, 0.0)
        
        avg_gain = gain.rolling(window=period, min_periods=period).mean()
        avg_loss = loss.rolling(window=period, min_periods=period).mean()
        
        # Use EMA for smoothing after initial SMA
        for i in range(period, len(prices)):
            avg_gain.iloc[i] = (avg_gain.iloc[i-1] * (period - 1) + gain.iloc[i]) / period
            avg_loss.iloc[i] = (avg_loss.iloc[i-1] * (period - 1) + loss.iloc[i]) / period
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50.0
    
    def calculate_ema(self, prices: pd.Series, period: int) -> float:
        """Calculate Exponential Moving Average."""
        ema = prices.ewm(span=period, adjust=False).mean()
        return float(ema.iloc[-1])
    
    def calculate_vwap(self, candles: pd.DataFrame) -> float:
        """Calculate Volume Weighted Average Price."""
        typical_price = (candles["high"] + candles["low"] + candles["close"]) / 3
        vwap = (typical_price * candles["volume"]).cumsum() / candles["volume"].cumsum()
        return float(vwap.iloc[-1])
    
    def calculate_atr(self, candles: pd.DataFrame, period: int) -> float:
        """Calculate Average True Range."""
        high = candles["high"]
        low = candles["low"]
        close = candles["close"]
        
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        
        return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else 0.0
    
    def calculate_atr_average(self, candles: pd.DataFrame, period: int) -> float:
        """Calculate longer-term ATR average for comparison."""
        high = candles["high"]
        low = candles["low"]
        close = candles["close"]
        
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period * 2).mean()  # Double period for average
        
        return float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else 0.0
    
    def detect_volume_spike(self, candles: pd.DataFrame) -> bool:
        """Detect if current volume is a spike."""
        if len(candles) < 20:
            return False
        
        avg_volume = candles["volume"].tail(20).mean()
        current_volume = candles["volume"].iloc[-1]
        
        return current_volume > avg_volume * VOLUME_SPIKE_MULTIPLIER
    
    def determine_trend(self, indicators: Dict) -> str:
        """Determine current trend based on EMAs."""
        ema_fast = indicators.get("ema_fast", 0)
        ema_slow = indicators.get("ema_slow", 0)
        
        if ema_fast > ema_slow * 1.001:  # 0.1% buffer
            return "BULLISH"
        elif ema_fast < ema_slow * 0.999:
            return "BEARISH"
        else:
            return "NEUTRAL"
    
    def calculate_sr_levels(self, candles: pd.DataFrame) -> tuple:
        """Calculate support and resistance levels."""
        if len(candles) < 50:
            return (candles["low"].min(), candles["high"].max())
        
        recent = candles.tail(50)
        
        # Simple pivot point method
        pivot = (recent["high"].max() + recent["low"].min() + recent["close"].iloc[-1]) / 3
        
        support = 2 * pivot - recent["high"].max()
        resistance = 2 * pivot - recent["low"].min()
        
        return (float(support), float(resistance))
    
    def calculate_momentum(self, candles: pd.DataFrame, period: int = 10) -> float:
        """Calculate price momentum."""
        if len(candles) < period:
            return 0.0
        
        current_price = candles["close"].iloc[-1]
        past_price = candles["close"].iloc[-period]
        
        return ((current_price - past_price) / past_price) * 100
    
    def calculate_volatility(self, candles: pd.DataFrame, period: int = 20) -> float:
        """Calculate price volatility (standard deviation of returns)."""
        if len(candles) < period:
            return 0.0
        
        returns = candles["close"].pct_change().tail(period)
        return float(returns.std() * np.sqrt(period))
    
    def get_signal_levels(self, indicators: Dict, direction: str) -> Dict:
        """
        Calculate entry, stop loss, and take profit levels based on indicators.
        
        Args:
            indicators: Calculated indicators
            direction: "BUY" or "SELL"
            
        Returns:
            Dictionary with entry, sl, tp levels
        """
        current_price = indicators.get("current_price", 0)
        atr = indicators.get("atr", 0)
        support = indicators.get("support", 0)
        resistance = indicators.get("resistance", 0)
        
        if direction == "BUY":
            entry = current_price
            sl = max(current_price - (atr * 1.5), support)
            tp = min(current_price + (atr * 2.5), resistance)
        else:  # SELL
            entry = current_price
            sl = min(current_price + (atr * 1.5), resistance)
            tp = max(current_price - (atr * 2.5), support)
        
        return {
            "entry": round(entry, 8),
            "sl": round(sl, 8),
            "tp": round(tp, 8),
            "risk_reward": abs(tp - entry) / abs(entry - sl) if abs(entry - sl) > 0 else 0
        }
