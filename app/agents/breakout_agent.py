"""
Breakout Agent - Identifies breakout opportunities.
Looks for price breaking key support/resistance with volume.
"""

from typing import Dict

from app.agents.base_agent import BaseAgent, AgentSignal


class BreakoutAgent(BaseAgent):
    """
    Breakout trading agent.
    Identifies price breaking through support/resistance levels.
    """
    
    def __init__(self):
        super().__init__("BreakoutAgent")
    
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """Analyze breakout conditions and produce signal."""
        
        if not indicators:
            return self._hold_signal("Insufficient indicator data")
        
        # Extract indicators
        current_price = indicators.get("current_price", 0)
        support = indicators.get("support", 0)
        resistance = indicators.get("resistance", 0)
        volume_spike = indicators.get("volume_spike", False)
        volume_ratio = indicators.get("volume_ratio", 1.0)
        atr = indicators.get("atr", 0)
        high_24h = indicators.get("high_24h", 0)
        low_24h = indicators.get("low_24h", 0)
        momentum = indicators.get("momentum", 0)
        volatility = indicators.get("volatility", 0)
        
        confidence = 0.0
        action = "HOLD"
        reasons = []
        
        # Calculate breakout thresholds (using ATR)
        breakout_buffer = atr * 0.5 if atr > 0 else current_price * 0.001
        
        # Bullish breakout (above resistance)
        if resistance > 0 and current_price > resistance + breakout_buffer:
            confidence += 0.30
            reasons.append(f"Price broke above resistance {resistance:.2f}")
            
            # Breaking 24h high is significant
            if current_price > high_24h:
                confidence += 0.20
                reasons.append(f"New 24h high broken ({high_24h:.2f})")
            
            # Volume confirmation is crucial for breakouts
            if volume_spike:
                confidence += 0.25
                reasons.append(f"Strong volume confirms ({volume_ratio:.1f}x avg)")
            elif volume_ratio > 1.3:
                confidence += 0.15
                reasons.append(f"Good volume ({volume_ratio:.1f}x avg)")
            else:
                confidence -= 0.20
                reasons.append("Warning: Low volume breakout")
            
            # Momentum should be positive
            if momentum > 0.5:
                confidence += 0.10
                reasons.append(f"Positive momentum ({momentum:.2f}%)")
            
            if confidence >= 0.5:
                action = "BUY"
                
        # Bearish breakout (below support)
        elif support > 0 and current_price < support - breakout_buffer:
            confidence += 0.30
            reasons.append(f"Price broke below support {support:.2f}")
            
            # Breaking 24h low is significant
            if current_price < low_24h:
                confidence += 0.20
                reasons.append(f"New 24h low broken ({low_24h:.2f})")
            
            # Volume confirmation
            if volume_spike:
                confidence += 0.25
                reasons.append(f"Strong volume confirms ({volume_ratio:.1f}x avg)")
            elif volume_ratio > 1.3:
                confidence += 0.15
                reasons.append(f"Good volume ({volume_ratio:.1f}x avg)")
            else:
                confidence -= 0.20
                reasons.append("Warning: Low volume breakdown")
            
            # Momentum should be negative
            if momentum < -0.5:
                confidence += 0.10
                reasons.append(f"Negative momentum ({momentum:.2f}%)")
            
            if confidence >= 0.5:
                action = "SELL"
        
        # Check for potential breakout setup (consolidation near levels)
        elif resistance > 0 and support > 0:
            range_size = resistance - support
            position_in_range = (current_price - support) / range_size if range_size > 0 else 0.5
            
            if position_in_range > 0.85:
                reasons.append(f"Watching resistance at {resistance:.2f}")
            elif position_in_range < 0.15:
                reasons.append(f"Watching support at {support:.2f}")
            else:
                reasons.append("No breakout setup - price in range")
        else:
            reasons.append("Unable to identify S/R levels")
        
        # Calculate levels
        entry, sl, tp = None, None, None
        if action != "HOLD" and atr > 0:
            entry = current_price
            if action == "BUY":
                # SL below the broken resistance (now support)
                sl = resistance - (atr * 0.5)
                # TP at next resistance or ATR-based
                tp = current_price + (atr * 3)
            else:
                # SL above the broken support (now resistance)
                sl = support + (atr * 0.5)
                # TP at next support or ATR-based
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
