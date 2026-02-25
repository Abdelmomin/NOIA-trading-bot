"""
Mean Reversion Agent - Identifies oversold/overbought conditions.
Requires volume confirmation for entries.
"""

from typing import Dict

from app.agents.base_agent import BaseAgent, AgentSignal


class MeanReversionAgent(BaseAgent):
    """
    Mean reversion trading agent.
    Looks for extreme RSI conditions with volume confirmation.
    """
    
    def __init__(self):
        super().__init__("MeanReversionAgent")
    
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """Analyze mean reversion conditions and produce signal."""
        
        if not indicators:
            return self._hold_signal("Insufficient indicator data")
        
        # Extract indicators
        rsi_7 = indicators.get("rsi_7", 50)
        rsi_14 = indicators.get("rsi_14", 50)
        current_price = indicators.get("current_price", 0)
        vwap = indicators.get("vwap", 0)
        volume_spike = indicators.get("volume_spike", False)
        volume_ratio = indicators.get("volume_ratio", 1.0)
        atr = indicators.get("atr", 0)
        trend = indicators.get("trend", "NEUTRAL")
        support = indicators.get("support", 0)
        resistance = indicators.get("resistance", 0)
        
        confidence = 0.0
        action = "HOLD"
        reasons = []
        
        # Oversold conditions (potential BUY)
        if rsi_7 < 25 or rsi_14 < 30:
            confidence += 0.30
            reasons.append(f"Oversold RSI7={rsi_7:.1f}, RSI14={rsi_14:.1f}")
            
            # Extreme oversold
            if rsi_7 < 20:
                confidence += 0.15
                reasons.append("Extreme oversold condition")
            
            # Volume confirmation
            if volume_spike:
                confidence += 0.20
                reasons.append(f"Volume spike confirms ({volume_ratio:.1f}x avg)")
            elif volume_ratio > 1.2:
                confidence += 0.10
                reasons.append(f"Above average volume ({volume_ratio:.1f}x)")
            
            # Price near support
            if support > 0 and current_price <= support * 1.02:
                confidence += 0.15
                reasons.append("Price at support level")
            
            # Price below VWAP (discount)
            if current_price < vwap:
                confidence += 0.10
                reasons.append("Price below VWAP")
            
            # Penalize if in strong downtrend
            if trend == "BEARISH":
                confidence -= 0.15
                reasons.append("Warning: Against bearish trend")
            
            if confidence >= 0.45:
                action = "BUY"
                
        # Overbought conditions (potential SELL)
        elif rsi_7 > 75 or rsi_14 > 70:
            confidence += 0.30
            reasons.append(f"Overbought RSI7={rsi_7:.1f}, RSI14={rsi_14:.1f}")
            
            # Extreme overbought
            if rsi_7 > 80:
                confidence += 0.15
                reasons.append("Extreme overbought condition")
            
            # Volume confirmation
            if volume_spike:
                confidence += 0.20
                reasons.append(f"Volume spike confirms ({volume_ratio:.1f}x avg)")
            elif volume_ratio > 1.2:
                confidence += 0.10
                reasons.append(f"Above average volume ({volume_ratio:.1f}x)")
            
            # Price near resistance
            if resistance > 0 and current_price >= resistance * 0.98:
                confidence += 0.15
                reasons.append("Price at resistance level")
            
            # Price above VWAP (premium)
            if current_price > vwap:
                confidence += 0.10
                reasons.append("Price above VWAP")
            
            # Penalize if in strong uptrend
            if trend == "BULLISH":
                confidence -= 0.15
                reasons.append("Warning: Against bullish trend")
            
            if confidence >= 0.45:
                action = "SELL"
        
        else:
            reasons.append("RSI in neutral zone, no mean reversion setup")
        
        # Calculate levels
        entry, sl, tp = None, None, None
        if action != "HOLD" and atr > 0:
            entry = current_price
            if action == "BUY":
                sl = current_price - (atr * 1.5)
                # Target VWAP or resistance
                tp = min(vwap if vwap > current_price else current_price + (atr * 2), resistance)
            else:
                sl = current_price + (atr * 1.5)
                # Target VWAP or support
                tp = max(vwap if vwap < current_price else current_price - (atr * 2), support)
        
        reasoning = f"{symbol}: " + "; ".join(reasons)
        
        return self._create_signal(
            action=action,
            confidence=confidence,
            reasoning=reasoning,
            entry=entry,
            sl=sl,
            tp=tp
        )
