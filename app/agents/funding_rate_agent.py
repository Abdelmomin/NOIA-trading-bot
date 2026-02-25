"""
Funding Rate Bias Agent - Uses funding rate as sentiment indicator.
Extreme funding rates can indicate crowded trades.
"""

from typing import Dict

from app.agents.base_agent import BaseAgent, AgentSignal
from app.config import FUNDING_RATE_EXTREME


class FundingRateBiasAgent(BaseAgent):
    """
    Funding rate analysis agent.
    Uses funding rate as sentiment/positioning indicator.
    """
    
    def __init__(self):
        super().__init__("FundingRateBiasAgent")
        self.extreme_threshold = FUNDING_RATE_EXTREME
    
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """Analyze funding rate and produce signal."""
        
        if not indicators:
            return self._hold_signal("Insufficient indicator data")
        
        # Extract indicators
        funding_rate = indicators.get("funding_rate", 0)
        current_price = indicators.get("current_price", 0)
        trend = indicators.get("trend", "NEUTRAL")
        rsi_14 = indicators.get("rsi_14", 50)
        volume_spike = indicators.get("volume_spike", False)
        atr = indicators.get("atr", 0)
        momentum = indicators.get("momentum", 0)
        
        confidence = 0.0
        action = "HOLD"
        reasons = []
        
        # Convert to percentage for readability
        funding_pct = funding_rate * 100
        
        reasons.append(f"Funding rate: {funding_pct:.4f}%")
        
        # Extreme positive funding (longs pay shorts)
        # This indicates crowded long positions - potential SHORT signal
        if funding_rate > self.extreme_threshold:
            confidence += 0.25
            reasons.append("Extreme positive funding - longs crowded")
            
            # If price momentum is weakening, stronger signal
            if momentum < 0:
                confidence += 0.20
                reasons.append("Momentum turning negative")
            
            # RSI showing overbought confirms
            if rsi_14 > 65:
                confidence += 0.15
                reasons.append(f"RSI overbought ({rsi_14:.1f})")
            
            # Volume spike adds conviction
            if volume_spike:
                confidence += 0.15
                reasons.append("Volume confirms potential reversal")
            
            # If trend is already bearish, funding adds confluence
            if trend == "BEARISH":
                confidence += 0.10
                reasons.append("Trend alignment")
            
            if confidence >= 0.5:
                action = "SELL"
                reasons.append("Contrarian SHORT: Funding imbalance")
                
        # Extreme negative funding (shorts pay longs)
        # This indicates crowded short positions - potential LONG signal
        elif funding_rate < -self.extreme_threshold:
            confidence += 0.25
            reasons.append("Extreme negative funding - shorts crowded")
            
            # If price momentum is strengthening, stronger signal
            if momentum > 0:
                confidence += 0.20
                reasons.append("Momentum turning positive")
            
            # RSI showing oversold confirms
            if rsi_14 < 35:
                confidence += 0.15
                reasons.append(f"RSI oversold ({rsi_14:.1f})")
            
            # Volume spike adds conviction
            if volume_spike:
                confidence += 0.15
                reasons.append("Volume confirms potential reversal")
            
            # If trend is already bullish, funding adds confluence
            if trend == "BULLISH":
                confidence += 0.10
                reasons.append("Trend alignment")
            
            if confidence >= 0.5:
                action = "BUY"
                reasons.append("Contrarian LONG: Funding imbalance")
        
        # Moderate funding - use as filter/bias
        elif abs(funding_rate) > self.extreme_threshold * 0.5:
            if funding_rate > 0:
                reasons.append("Moderate positive funding - slight long bias in market")
                # Slight bearish bias
                if trend == "BEARISH" and rsi_14 > 50:
                    confidence += 0.15
                    reasons.append("Aligns with bearish setup")
            else:
                reasons.append("Moderate negative funding - slight short bias in market")
                # Slight bullish bias
                if trend == "BULLISH" and rsi_14 < 50:
                    confidence += 0.15
                    reasons.append("Aligns with bullish setup")
        
        else:
            reasons.append("Funding neutral - no strong positioning bias")
        
        # Calculate levels
        entry, sl, tp = None, None, None
        if action != "HOLD" and atr > 0:
            entry = current_price
            if action == "BUY":
                sl = current_price - (atr * 2)  # Wider stop for contrarian trades
                tp = current_price + (atr * 3)
            else:
                sl = current_price + (atr * 2)
                tp = current_price - (atr * 3)
        
        reasoning = f"{symbol}: " + "; ".join(reasons)
        
        return self._create_signal(
            action=action,
            confidence=confidence,
            reasoning=reasoning,
            entry=entry,
            sl=sl,
            tp=tp
        )
