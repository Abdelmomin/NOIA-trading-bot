"""
Base Agent class - Abstract base for all strategy agents.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)


@dataclass
class AgentSignal:
    """Represents an agent's trading signal."""
    agent_name: str
    action: str  # BUY, SELL, HOLD
    confidence: float  # 0.0 to 1.0
    reasoning: str
    suggested_entry: Optional[float] = None
    suggested_sl: Optional[float] = None
    suggested_tp: Optional[float] = None
    
    def to_dict(self) -> Dict:
        return {
            "agent": self.agent_name,
            "action": self.action,
            "confidence": self.confidence,
            "reasoning": self.reasoning,
            "suggested_entry": self.suggested_entry,
            "suggested_sl": self.suggested_sl,
            "suggested_tp": self.suggested_tp
        }


class BaseAgent(ABC):
    """
    Abstract base class for all trading strategy agents.
    Each agent analyzes market data and produces trading signals.
    """
    
    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"agent.{name}")
    
    @abstractmethod
    def analyze(self, symbol: str, indicators: Dict) -> AgentSignal:
        """
        Analyze market data and produce a signal.
        
        Args:
            symbol: Trading pair symbol
            indicators: Dictionary of calculated indicators
            
        Returns:
            AgentSignal with action, confidence, and reasoning
        """
        pass
    
    def _create_signal(
        self,
        action: str,
        confidence: float,
        reasoning: str,
        entry: Optional[float] = None,
        sl: Optional[float] = None,
        tp: Optional[float] = None
    ) -> AgentSignal:
        """Helper to create a signal."""
        return AgentSignal(
            agent_name=self.name,
            action=action,
            confidence=min(1.0, max(0.0, confidence)),
            reasoning=reasoning,
            suggested_entry=entry,
            suggested_sl=sl,
            suggested_tp=tp
        )
    
    def _hold_signal(self, reason: str) -> AgentSignal:
        """Create a HOLD signal."""
        return self._create_signal("HOLD", 0.0, reason)
