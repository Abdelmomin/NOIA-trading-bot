"""
Momentum Agent - Analyzes trend strength and direction.
Uses EMA crossovers and RSI momentum for signals.
"""

from typing import Dict

from app.agents.base_agent import BaseAgent, AgentSignal


class MomentumAgent(BaseAgent):
    """
    Momentum-based trading agent.
    Focuses on trend strength and direction using EMAs and RSI.
    """
    
    def __init__(self):
        super().__init__("MomentumAgent")
    
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """Analyze momentum indicators and produce signal."""
        
        if not indicators:
            return self._hold_signal("Insufficient indicator data")
        
        # Extract indicators
        ema_fast = indicators.get("ema_fast", 0)
        ema_slow = indicators.get("ema_slow", 0)
        rsi_14 = indicators.get("rsi_14", 50)
        trend = indicators.get("trend", "NEUTRAL")
        momentum = indicators.get("momentum", 0)
        current_price = indicators.get("current_price", 0)
        atr = indicators.get("atr", 0)
        
        confidence = 0.0
        action = "HOLD"
        reasons = []
        
        # Calculate EMA separation percentage
        ema_separation = ((ema_fast - ema_slow) / ema_slow * 100) if ema_slow > 0 else 0
        
        # Bullish momentum conditions
        if trend == "BULLISH":
            confidence += 0.25
            reasons.append(f"Bullish trend (EMA9 > EMA21 by {ema_separation:.2f}%)")
            
            # Strong momentum
            if momentum > 1.0:
                confidence += 0.15
                reasons.append(f"Strong positive momentum ({momentum:.2f}%)")
            
            # RSI confirms but not overbought
            if 50 < rsi_14 < 70:
                confidence += 0.20
                reasons.append(f"RSI confirms momentum ({rsi_14:.1f})")
            elif rsi_14 >= 70:
                confidence -= 0.15
                reasons.append(f"RSI overbought warning ({rsi_14:.1f})")
            
            # Price above both EMAs
            if current_price > ema_fast > ema_slow:
                confidence += 0.15
                reasons.append("Price above both EMAs")
            
            if confidence >= 0.4:
                action = "BUY"
                
        # Bearish momentum conditions
        elif trend == "BEARISH":
            confidence += 0.25
            reasons.append(f"Bearish trend (EMA9 < EMA21 by {abs(ema_separation):.2f}%)")
            
            # Strong negative momentum
            if momentum < -1.0:
                confidence += 0.15
                reasons.append(f"Strong negative momentum ({momentum:.2f}%)")
            
            # RSI confirms but not oversold
            if 30 < rsi_14 < 50:
                confidence += 0.20
                reasons.append(f"RSI confirms weakness ({rsi_14:.1f})")
            elif rsi_14 <= 30:
                confidence -= 0.15
                reasons.append(f"RSI oversold warning ({rsi_14:.1f})")
            
            # Price below both EMAs
            if current_price < ema_fast < ema_slow:
                confidence += 0.15
                reasons.append("Price below both EMAs")
            
            if confidence >= 0.4:
                action = "SELL"
        
        else:
            reasons.append("No clear trend direction")
        
        # Calculate levels if we have a signal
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
