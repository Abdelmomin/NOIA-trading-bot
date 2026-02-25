"""
Meta Decision Agent - Combines all agent outputs into final signal.
Uses weighted voting system with risk filters.
"""

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.agents.base_agent import AgentSignal
from app.config import (
    AGENT_WEIGHTS,
    MIN_CONFIDENCE,
    MIN_RISK_REWARD_RATIO
)

logger = logging.getLogger(__name__)


@dataclass
class FinalSignal:
    """Represents the final trading signal after meta decision."""
    symbol: str
    direction: str  # BUY, SELL, or NONE
    entry: float
    sl: float
    tp: float
    confidence: float
    risk_percent: float
    reasoning: str
    agent_votes: Dict[str, Dict]
    is_valid: bool
    rejection_reason: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "direction": self.direction,
            "entry": self.entry,
            "sl": self.sl,
            "tp": self.tp,
            "confidence": round(self.confidence, 3),
            "risk_percent": round(self.risk_percent, 3),
            "reasoning": self.reasoning,
            "agent_votes": self.agent_votes,
            "is_valid": self.is_valid,
            "rejection_reason": self.rejection_reason
        }


class MetaDecisionAgent:
    """
    Combines agent signals into final trading decision.
    Applies weighted voting and filters.
    """
    
    def __init__(self):
        self.weights = AGENT_WEIGHTS
        self.min_confidence = MIN_CONFIDENCE
        self.min_risk_reward = MIN_RISK_REWARD_RATIO
    
    def make_decision(
        self,
        symbol: str,
        agent_signals: List[AgentSignal],
        indicators: Dict
    ) -> FinalSignal:
        """
        Combine agent signals and produce final decision.
        
        Args:
            symbol: Trading symbol
            agent_signals: List of signals from all agents
            indicators: Current market indicators
            
        Returns:
            FinalSignal with combined decision
        """
        if not agent_signals:
            return self._create_rejected_signal(
                symbol, "No agent signals available"
            )
        
        # Collect votes by direction
        buy_votes = []
        sell_votes = []
        hold_count = 0
        
        agent_votes = {}
        
        for signal in agent_signals:
            agent_votes[signal.agent_name] = {
                "action": signal.action,
                "confidence": round(signal.confidence, 3)
            }
            
            if signal.action == "BUY" and signal.confidence > 0.3:
                buy_votes.append(signal)
            elif signal.action == "SELL" and signal.confidence > 0.3:
                sell_votes.append(signal)
            else:
                hold_count += 1
        
        # Check for conflicting signals
        if buy_votes and sell_votes:
            buy_weight = self._calculate_weighted_confidence(buy_votes)
            sell_weight = self._calculate_weighted_confidence(sell_votes)
            
            # Signals conflict - need strong majority
            if abs(buy_weight - sell_weight) < 0.3:
                return self._create_rejected_signal(
                    symbol,
                    f"Conflicting signals: BUY({buy_weight:.2f}) vs SELL({sell_weight:.2f})",
                    agent_votes
                )
        
        # Determine dominant direction
        if len(buy_votes) > len(sell_votes) and buy_votes:
            direction = "BUY"
            winning_signals = buy_votes
        elif len(sell_votes) > len(buy_votes) and sell_votes:
            direction = "SELL"
            winning_signals = sell_votes
        elif buy_votes:
            direction = "BUY"
            winning_signals = buy_votes
        elif sell_votes:
            direction = "SELL"
            winning_signals = sell_votes
        else:
            return self._create_rejected_signal(
                symbol,
                "No actionable signals from agents",
                agent_votes
            )
        
        # Calculate combined confidence
        combined_confidence = self._calculate_weighted_confidence(winning_signals)
        
        # Check minimum confidence
        if combined_confidence < self.min_confidence:
            return self._create_rejected_signal(
                symbol,
                f"Confidence {combined_confidence:.2f} below threshold {self.min_confidence}",
                agent_votes
            )
        
        # Calculate consensus entry/SL/TP
        entry, sl, tp = self._calculate_consensus_levels(winning_signals, indicators, direction)
        
        # Calculate risk/reward
        risk_reward = self._calculate_risk_reward(entry, sl, tp, direction)
        
        if risk_reward < self.min_risk_reward:
            return self._create_rejected_signal(
                symbol,
                f"Risk/Reward {risk_reward:.2f} below minimum {self.min_risk_reward}",
                agent_votes
            )
        
        # Build reasoning from top agents
        reasoning_parts = []
        sorted_signals = sorted(winning_signals, key=lambda s: s.confidence, reverse=True)
        for sig in sorted_signals[:3]:
            reasoning_parts.append(f"[{sig.agent_name}] {sig.reasoning}")
        
        combined_reasoning = " | ".join(reasoning_parts)
        
        # Calculate risk percentage (will be adjusted by Risk Engine)
        risk_percent = 0.02  # Default 2%, will be adjusted
        
        return FinalSignal(
            symbol=symbol,
            direction=direction,
            entry=round(entry, 8),
            sl=round(sl, 8),
            tp=round(tp, 8),
            confidence=combined_confidence,
            risk_percent=risk_percent,
            reasoning=combined_reasoning,
            agent_votes=agent_votes,
            is_valid=True
        )
    
    def _calculate_weighted_confidence(self, signals: List[AgentSignal]) -> float:
        """Calculate weighted average confidence from signals."""
        if not signals:
            return 0.0
        
        total_weight = 0.0
        weighted_confidence = 0.0
        
        for signal in signals:
            weight = self.weights.get(signal.agent_name, 0.1)
            weighted_confidence += signal.confidence * weight
            total_weight += weight
        
        return weighted_confidence / total_weight if total_weight > 0 else 0.0
    
    def _calculate_consensus_levels(
        self,
        signals: List[AgentSignal],
        indicators: Dict,
        direction: str
    ) -> tuple:
        """Calculate consensus entry, SL, TP from signals."""
        entries = []
        sls = []
        tps = []
        
        for signal in signals:
            if signal.suggested_entry:
                weight = self.weights.get(signal.agent_name, 0.1)
                entries.append((signal.suggested_entry, weight))
            if signal.suggested_sl:
                weight = self.weights.get(signal.agent_name, 0.1)
                sls.append((signal.suggested_sl, weight))
            if signal.suggested_tp:
                weight = self.weights.get(signal.agent_name, 0.1)
                tps.append((signal.suggested_tp, weight))
        
        # Weighted average for entry
        if entries:
            entry = sum(e * w for e, w in entries) / sum(w for _, w in entries)
        else:
            entry = indicators.get("current_price", 0)
        
        # For SL, use the most conservative (closest to entry)
        if sls:
            if direction == "BUY":
                sl = max(s for s, _ in sls)  # Highest SL for long
            else:
                sl = min(s for s, _ in sls)  # Lowest SL for short
        else:
            atr = indicators.get("atr", entry * 0.01)
            sl = entry - (atr * 1.5) if direction == "BUY" else entry + (atr * 1.5)
        
        # For TP, use weighted average
        if tps:
            tp = sum(t * w for t, w in tps) / sum(w for _, w in tps)
        else:
            atr = indicators.get("atr", entry * 0.01)
            tp = entry + (atr * 2.5) if direction == "BUY" else entry - (atr * 2.5)
        
        return entry, sl, tp
    
    def _calculate_risk_reward(
        self,
        entry: float,
        sl: float,
        tp: float,
        direction: str
    ) -> float:
        """Calculate risk/reward ratio."""
        if direction == "BUY":
            risk = entry - sl
            reward = tp - entry
        else:
            risk = sl - entry
            reward = entry - tp
        
        if risk <= 0:
            return 0.0
        
        return reward / risk
    
    def _create_rejected_signal(
        self,
        symbol: str,
        reason: str,
        agent_votes: Dict = None
    ) -> FinalSignal:
        """Create a rejected signal."""
        return FinalSignal(
            symbol=symbol,
            direction="NONE",
            entry=0.0,
            sl=0.0,
            tp=0.0,
            confidence=0.0,
            risk_percent=0.0,
            reasoning="",
            agent_votes=agent_votes or {},
            is_valid=False,
            rejection_reason=reason
        )
