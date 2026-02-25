"""
Multi-Timeframe Analysis (MTF) Engine.
Analyzes multiple timeframes to confirm signals and improve accuracy.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import aiohttp
import pandas as pd

from app.config import BINANCE_REST_URL
from app.indicator_engine import IndicatorEngine

logger = logging.getLogger(__name__)


@dataclass
class TimeframeData:
    """Holds data and indicators for a specific timeframe."""
    timeframe: str
    candles: pd.DataFrame
    indicators: Dict
    trend: str  # 'bullish', 'bearish', 'neutral'
    momentum: str  # 'strong', 'weak', 'neutral'
    last_update: Optional[datetime] = None


@dataclass
class MTFAnalysis:
    """Multi-timeframe analysis result."""
    symbol: str
    primary_trend: str  # Overall trend direction
    trend_alignment: float  # 0-1, how aligned are all timeframes
    trend_strength: str  # 'strong', 'moderate', 'weak'
    momentum_score: float  # -1 to 1
    support_levels: List[float]
    resistance_levels: List[float]
    key_level_proximity: float  # Distance to nearest key level (%)
    higher_tf_bias: str  # 'bullish', 'bearish', 'neutral'
    recommended_direction: Optional[str]  # 'BUY', 'SELL', None
    confidence_boost: float  # Additional confidence from MTF alignment
    analysis_details: Dict


class MTFEngine:
    """
    Multi-Timeframe Analysis Engine.
    Analyzes 5m, 15m, 1h, and 4h timeframes to confirm signals.
    """
    
    # Timeframes to analyze (in order of importance for trend)
    TIMEFRAMES = ['1m', '5m', '15m', '1h', '4h']
    
    # Weights for each timeframe in trend calculation
    TIMEFRAME_WEIGHTS = {
        '1m': 0.05,   # Entry timing only
        '5m': 0.15,   # Short-term momentum
        '15m': 0.25,  # Medium-term trend
        '1h': 0.30,   # Primary trend
        '4h': 0.25    # Higher timeframe bias
    }
    
    def __init__(self):
        self.indicator_engine = IndicatorEngine()
        self.timeframe_data: Dict[str, Dict[str, TimeframeData]] = {}  # symbol -> tf -> data
        self._cache_duration = 60  # Cache data for 60 seconds
    
    async def fetch_timeframe_data(
        self,
        symbol: str,
        timeframe: str,
        limit: int = 100
    ) -> Optional[pd.DataFrame]:
        """Fetch candle data for a specific timeframe."""
        url = f"{BINANCE_REST_URL}/fapi/v1/klines"
        params = {
            "symbol": symbol,
            "interval": timeframe,
            "limit": limit
        }
        
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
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
                        
                        return pd.DataFrame(candles)
                    else:
                        logger.error(f"Failed to fetch {timeframe} data for {symbol}: {response.status}")
        except Exception as e:
            logger.error(f"Error fetching {timeframe} data for {symbol}: {e}")
        
        return None
    
    async def analyze_symbol(self, symbol: str, funding_rate: float = 0.0) -> MTFAnalysis:
        """
        Perform multi-timeframe analysis on a symbol.
        
        Args:
            symbol: Trading pair symbol
            funding_rate: Current funding rate
            
        Returns:
            MTFAnalysis with comprehensive multi-timeframe insights
        """
        logger.debug(f"Starting MTF analysis for {symbol}")
        
        # Fetch all timeframes concurrently
        tasks = []
        for tf in self.TIMEFRAMES:
            tasks.append(self.fetch_timeframe_data(symbol, tf))
        
        results = await asyncio.gather(*tasks)
        
        # Process each timeframe
        timeframe_analyses = {}
        for i, tf in enumerate(self.TIMEFRAMES):
            candles = results[i]
            if candles is not None and len(candles) >= 30:
                indicators = self.indicator_engine.calculate_all(candles, funding_rate)
                trend = self._determine_trend(indicators)
                momentum = self._determine_momentum(indicators)
                
                timeframe_analyses[tf] = TimeframeData(
                    timeframe=tf,
                    candles=candles,
                    indicators=indicators,
                    trend=trend,
                    momentum=momentum,
                    last_update=datetime.now()
                )
        
        # Calculate composite analysis
        return self._compute_mtf_analysis(symbol, timeframe_analyses)
    
    def _determine_trend(self, indicators: Dict) -> str:
        """Determine trend direction from indicators."""
        ema_9 = indicators.get('ema_9', 0)
        ema_21 = indicators.get('ema_21', 0)
        close = indicators.get('close', 0)
        vwap = indicators.get('vwap', 0)
        
        bullish_signals = 0
        bearish_signals = 0
        
        # EMA alignment
        if ema_9 > ema_21:
            bullish_signals += 1
        elif ema_9 < ema_21:
            bearish_signals += 1
        
        # Price vs EMAs
        if close > ema_9 > ema_21:
            bullish_signals += 1
        elif close < ema_9 < ema_21:
            bearish_signals += 1
        
        # Price vs VWAP
        if vwap > 0:
            if close > vwap:
                bullish_signals += 1
            elif close < vwap:
                bearish_signals += 1
        
        if bullish_signals >= 2:
            return 'bullish'
        elif bearish_signals >= 2:
            return 'bearish'
        return 'neutral'
    
    def _determine_momentum(self, indicators: Dict) -> str:
        """Determine momentum strength from indicators."""
        rsi_14 = indicators.get('rsi_14', 50)
        volume_ratio = indicators.get('volume_ratio', 1.0)
        
        # RSI momentum
        if rsi_14 > 60 or rsi_14 < 40:
            if volume_ratio > 1.2:
                return 'strong'
        
        if 45 <= rsi_14 <= 55 and volume_ratio < 0.8:
            return 'weak'
        
        return 'neutral'
    
    def _compute_mtf_analysis(
        self,
        symbol: str,
        timeframe_data: Dict[str, TimeframeData]
    ) -> MTFAnalysis:
        """Compute comprehensive MTF analysis from all timeframes."""
        
        if not timeframe_data:
            return MTFAnalysis(
                symbol=symbol,
                primary_trend='neutral',
                trend_alignment=0.0,
                trend_strength='weak',
                momentum_score=0.0,
                support_levels=[],
                resistance_levels=[],
                key_level_proximity=100.0,
                higher_tf_bias='neutral',
                recommended_direction=None,
                confidence_boost=0.0,
                analysis_details={}
            )
        
        # Calculate weighted trend score
        trend_score = 0.0
        total_weight = 0.0
        trend_counts = {'bullish': 0, 'bearish': 0, 'neutral': 0}
        
        for tf, data in timeframe_data.items():
            weight = self.TIMEFRAME_WEIGHTS.get(tf, 0.1)
            total_weight += weight
            
            trend_counts[data.trend] += 1
            
            if data.trend == 'bullish':
                trend_score += weight
            elif data.trend == 'bearish':
                trend_score -= weight
        
        if total_weight > 0:
            trend_score = trend_score / total_weight
        
        # Determine primary trend
        if trend_score > 0.3:
            primary_trend = 'bullish'
        elif trend_score < -0.3:
            primary_trend = 'bearish'
        else:
            primary_trend = 'neutral'
        
        # Calculate trend alignment (how many timeframes agree)
        max_count = max(trend_counts.values())
        trend_alignment = max_count / len(timeframe_data) if timeframe_data else 0
        
        # Determine trend strength
        if trend_alignment >= 0.8 and abs(trend_score) > 0.5:
            trend_strength = 'strong'
        elif trend_alignment >= 0.6 and abs(trend_score) > 0.3:
            trend_strength = 'moderate'
        else:
            trend_strength = 'weak'
        
        # Calculate momentum score
        momentum_score = 0.0
        momentum_count = 0
        for tf, data in timeframe_data.items():
            if data.momentum == 'strong':
                momentum_score += 1 if data.trend == 'bullish' else -1
            elif data.momentum == 'weak':
                momentum_score += 0.3 if data.trend == 'bullish' else -0.3
            momentum_count += 1
        
        if momentum_count > 0:
            momentum_score = momentum_score / momentum_count
        
        # Get higher timeframe bias (1h and 4h)
        higher_tf_trends = []
        for tf in ['1h', '4h']:
            if tf in timeframe_data:
                higher_tf_trends.append(timeframe_data[tf].trend)
        
        if higher_tf_trends.count('bullish') > higher_tf_trends.count('bearish'):
            higher_tf_bias = 'bullish'
        elif higher_tf_trends.count('bearish') > higher_tf_trends.count('bullish'):
            higher_tf_bias = 'bearish'
        else:
            higher_tf_bias = 'neutral'
        
        # Calculate support/resistance levels from higher timeframes
        support_levels, resistance_levels = self._calculate_key_levels(timeframe_data)
        
        # Calculate proximity to key levels
        current_price = self._get_current_price(timeframe_data)
        key_level_proximity = self._calculate_level_proximity(
            current_price, support_levels, resistance_levels
        )
        
        # Determine recommended direction
        recommended_direction = None
        if trend_alignment >= 0.6 and trend_strength in ['strong', 'moderate']:
            if primary_trend == 'bullish' and higher_tf_bias in ['bullish', 'neutral']:
                recommended_direction = 'BUY'
            elif primary_trend == 'bearish' and higher_tf_bias in ['bearish', 'neutral']:
                recommended_direction = 'SELL'
        
        # Calculate confidence boost from MTF alignment
        confidence_boost = 0.0
        if trend_alignment >= 0.8:
            confidence_boost = 0.15
        elif trend_alignment >= 0.6:
            confidence_boost = 0.10
        elif trend_alignment >= 0.4:
            confidence_boost = 0.05
        
        # Additional boost if higher TF aligns
        if recommended_direction:
            if (recommended_direction == 'BUY' and higher_tf_bias == 'bullish') or \
               (recommended_direction == 'SELL' and higher_tf_bias == 'bearish'):
                confidence_boost += 0.05
        
        return MTFAnalysis(
            symbol=symbol,
            primary_trend=primary_trend,
            trend_alignment=trend_alignment,
            trend_strength=trend_strength,
            momentum_score=momentum_score,
            support_levels=support_levels,
            resistance_levels=resistance_levels,
            key_level_proximity=key_level_proximity,
            higher_tf_bias=higher_tf_bias,
            recommended_direction=recommended_direction,
            confidence_boost=confidence_boost,
            analysis_details={
                'trend_score': trend_score,
                'trend_counts': trend_counts,
                'timeframe_trends': {tf: data.trend for tf, data in timeframe_data.items()},
                'timeframe_momentum': {tf: data.momentum for tf, data in timeframe_data.items()}
            }
        )
    
    def _calculate_key_levels(
        self,
        timeframe_data: Dict[str, TimeframeData]
    ) -> Tuple[List[float], List[float]]:
        """Calculate key support and resistance levels from higher timeframes."""
        support_levels = []
        resistance_levels = []
        
        # Use 1h and 4h for key levels
        for tf in ['1h', '4h']:
            if tf not in timeframe_data:
                continue
            
            candles = timeframe_data[tf].candles
            if candles is None or len(candles) < 20:
                continue
            
            recent_candles = candles.tail(50)
            
            # Find swing highs and lows
            highs = recent_candles['high'].values
            lows = recent_candles['low'].values
            
            # Simple pivot detection
            for i in range(2, len(highs) - 2):
                # Swing high
                if highs[i] > highs[i-1] and highs[i] > highs[i-2] and \
                   highs[i] > highs[i+1] and highs[i] > highs[i+2]:
                    resistance_levels.append(highs[i])
                
                # Swing low
                if lows[i] < lows[i-1] and lows[i] < lows[i-2] and \
                   lows[i] < lows[i+1] and lows[i] < lows[i+2]:
                    support_levels.append(lows[i])
        
        # Remove duplicates and sort
        support_levels = sorted(list(set(support_levels)))[-5:]  # Keep 5 nearest
        resistance_levels = sorted(list(set(resistance_levels)))[:5]  # Keep 5 nearest
        
        return support_levels, resistance_levels
    
    def _get_current_price(self, timeframe_data: Dict[str, TimeframeData]) -> float:
        """Get current price from the lowest timeframe available."""
        for tf in ['1m', '5m', '15m', '1h', '4h']:
            if tf in timeframe_data:
                candles = timeframe_data[tf].candles
                if candles is not None and len(candles) > 0:
                    return candles.iloc[-1]['close']
        return 0.0
    
    def _calculate_level_proximity(
        self,
        current_price: float,
        support_levels: List[float],
        resistance_levels: List[float]
    ) -> float:
        """Calculate proximity to nearest key level as percentage."""
        if current_price <= 0:
            return 100.0
        
        min_distance = float('inf')
        
        for level in support_levels + resistance_levels:
            distance = abs(current_price - level) / current_price * 100
            min_distance = min(min_distance, distance)
        
        return min_distance if min_distance != float('inf') else 100.0
    
    def should_filter_signal(
        self,
        signal_direction: str,
        mtf_analysis: MTFAnalysis,
        strict_mode: bool = False
    ) -> Tuple[bool, str]:
        """
        Determine if a signal should be filtered based on MTF analysis.
        
        Args:
            signal_direction: 'BUY' or 'SELL'
            mtf_analysis: Multi-timeframe analysis result
            strict_mode: If True, require strong alignment
            
        Returns:
            (should_filter, reason)
        """
        # Check if signal aligns with higher TF bias
        if strict_mode:
            if signal_direction == 'BUY' and mtf_analysis.higher_tf_bias == 'bearish':
                return True, "Signal against higher timeframe bearish bias"
            if signal_direction == 'SELL' and mtf_analysis.higher_tf_bias == 'bullish':
                return True, "Signal against higher timeframe bullish bias"
        
        # Check trend alignment
        if mtf_analysis.trend_alignment < 0.4:
            return True, f"Low timeframe alignment ({mtf_analysis.trend_alignment:.0%})"
        
        # Check if at key level (potential reversal zone)
        if mtf_analysis.key_level_proximity < 0.3:  # Within 0.3% of key level
            if signal_direction == 'BUY' and mtf_analysis.primary_trend == 'bearish':
                return True, "Buying at resistance in downtrend"
            if signal_direction == 'SELL' and mtf_analysis.primary_trend == 'bullish':
                return True, "Selling at support in uptrend"
        
        return False, ""
    
    def adjust_signal_confidence(
        self,
        base_confidence: float,
        signal_direction: str,
        mtf_analysis: MTFAnalysis
    ) -> float:
        """
        Adjust signal confidence based on MTF analysis.
        
        Args:
            base_confidence: Original confidence score
            signal_direction: 'BUY' or 'SELL'
            mtf_analysis: Multi-timeframe analysis result
            
        Returns:
            Adjusted confidence score
        """
        adjustment = 0.0
        
        # Add confidence boost from MTF alignment
        adjustment += mtf_analysis.confidence_boost
        
        # Boost if signal aligns with recommended direction
        if mtf_analysis.recommended_direction == signal_direction:
            adjustment += 0.05
        elif mtf_analysis.recommended_direction and mtf_analysis.recommended_direction != signal_direction:
            adjustment -= 0.10  # Penalty for going against MTF recommendation
        
        # Adjust based on trend strength
        if mtf_analysis.trend_strength == 'strong':
            if (signal_direction == 'BUY' and mtf_analysis.primary_trend == 'bullish') or \
               (signal_direction == 'SELL' and mtf_analysis.primary_trend == 'bearish'):
                adjustment += 0.05
        
        # Penalty for weak momentum
        if abs(mtf_analysis.momentum_score) < 0.2:
            adjustment -= 0.05
        
        # Cap the final confidence
        adjusted = min(max(base_confidence + adjustment, 0.0), 1.0)
        
        return adjusted


# Singleton instance
_mtf_engine: Optional[MTFEngine] = None


def get_mtf_engine() -> MTFEngine:
    """Get or create the MTF engine singleton."""
    global _mtf_engine
    if _mtf_engine is None:
        _mtf_engine = MTFEngine()
    return _mtf_engine
