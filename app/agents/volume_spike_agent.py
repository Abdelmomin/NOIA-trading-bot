"""
Volume Spike Agent - Monitors unusual volume activity.
Interprets volume spikes with price direction.
"""

from typing import Dict

from app.agents.base_agent import BaseAgent, AgentSignal


class VolumeSpikeAgent(BaseAgent):
    """
    Volume-based trading agent.
    Monitors volume spikes and interprets them with price action.
    """
    
    def __init__(self):
        super().__init__("VolumeSpikeAgent")
    
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """Analyze volume patterns and produce signal."""
        
        if not indicators:
            return self._hold_signal("Insufficient indicator data")
        
        # Extract indicators
        volume_spike = indicators.get("volume_spike", False)
        volume_ratio = indicators.get("volume_ratio", 1.0)
        volume_current = indicators.get("volume_current", 0)
        volume_avg = indicators.get("volume_avg", 0)
        current_price = indicators.get("current_price", 0)
        momentum = indicators.get("momentum", 0)
        rsi_14 = indicators.get("rsi_14", 50)
        trend = indicators.get("trend", "NEUTRAL")
        atr = indicators.get("atr", 0)
        vwap = indicators.get("vwap", 0)
        
        confidence = 0.0
        action = "HOLD"
        reasons = []
        
        # Check for volume spike
        if not volume_spike and volume_ratio < 1.5:
            reasons.append(f"No significant volume activity ({volume_ratio:.1f}x avg)")
            return self._create_signal("HOLD", 0.0, f"{symbol}: " + "; ".join(reasons))
        
        # Volume spike detected
        if volume_spike:
            confidence += 0.25
            reasons.append(f"Volume spike detected ({volume_ratio:.1f}x avg)")
        elif volume_ratio >= 1.5:
            confidence += 0.15
            reasons.append(f"Elevated volume ({volume_ratio:.1f}x avg)")
        
        # Interpret spike direction using momentum
        if momentum > 0.3:
            # Bullish volume
            confidence += 0.20
            reasons.append(f"Bullish price action (+{momentum:.2f}%)")
            
            # Price above VWAP confirms buying pressure
            if current_price > vwap:
                confidence += 0.15
                reasons.append("Price above VWAP - buying pressure")
            
            # Trend alignment
            if trend == "BULLISH":
                confidence += 0.15
                reasons.append("Volume aligns with trend")
            
            # RSI not overbought
            if rsi_14 < 65:
                confidence += 0.10
                reasons.append(f"RSI has room ({rsi_14:.1f})")
            elif rsi_14 > 75:
                confidence -= 0.15
                reasons.append(f"RSI overbought ({rsi_14:.1f})")
            
            if confidence >= 0.5:
                action = "BUY"
                
        elif momentum < -0.3:
            # Bearish volume
            confidence += 0.20
            reasons.append(f"Bearish price action ({momentum:.2f}%)")
            
            # Price below VWAP confirms selling pressure
            if current_price < vwap:
                confidence += 0.15
                reasons.append("Price below VWAP - selling pressure")
            
            # Trend alignment
            if trend == "BEARISH":
                confidence += 0.15
                reasons.append("Volume aligns with trend")
            
            # RSI not oversold
            if rsi_14 > 35:
                confidence += 0.10
                reasons.append(f"RSI has room ({rsi_14:.1f})")
            elif rsi_14 < 25:
                confidence -= 0.15
                reasons.append(f"RSI oversold ({rsi_14:.1f})")
            
            if confidence >= 0.5:
                action = "SELL"
                
        else:
            # Volume spike but no clear direction
            reasons.append("Volume spike but unclear direction")
            
            # Check for potential reversal at extremes
            if rsi_14 < 30 and current_price < vwap:
                confidence += 0.20
                reasons.append("Possible capitulation (reversal BUY)")
                if volume_ratio > 2.0:
                    confidence += 0.15
                    action = "BUY"
            elif rsi_14 > 70 and current_price > vwap:
                confidence += 0.20
                reasons.append("Possible exhaustion (reversal SELL)")
                if volume_ratio > 2.0:
                    confidence += 0.15
                    action = "SELL"
        
        # Very high volume spikes (>3x) are significant
        if volume_ratio > 3.0:
            confidence += 0.10
            reasons.append(f"Extreme volume ({volume_ratio:.1f}x) - high conviction")
        
        # Calculate levels
        entry, sl, tp = None, None, None
        if action != "HOLD" and atr > 0:
            entry = current_price
            if action == "BUY":
                sl = current_price - (atr * 1.5)
                tp = current_price + (atr * 2.5)
            else:
                sl = current_price + (atr * 1.5)
                tp = current_price - (atr * 2.5)
        
        reasoning = f"{symbol}: " + "; ".join(reasons)
        
        return self._create_signal(
            action=action,
            confidence=confidence,
            reasoning=reasoning,
            entry=entry,
            sl=sl,
            tp=tp
        )
