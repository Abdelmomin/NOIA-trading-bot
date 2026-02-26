"""
Skill Loader Module - Parses and loads rules from .md skill files.
Dynamically applies trading rules, risk management, and agent behavior.
"""

import os
import re
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from pathlib import Path

from app.config import SKILLS_DIR

logger = logging.getLogger(__name__)


@dataclass
class TradingRules:
    """Parsed trading rules from trading_rules.md"""
    min_confidence: float = 0.7
    min_risk_reward: float = 1.5
    max_risk_per_trade: float = 0.02
    max_positions: int = 3
    max_exposure: float = 0.06
    atr_sl_multiplier: float = 1.5
    rsi_oversold: float = 25.0
    rsi_overbought: float = 75.0
    funding_extreme: float = 0.0005
    min_volume_ratio: float = 0.5
    raw_rules: str = ""


@dataclass
class RiskRules:
    """Parsed risk management rules from risk_management_rules.md"""
    max_risk_per_trade: float = 0.02
    max_exposure: float = 0.06
    consecutive_loss_limit: int = 3
    cooldown_minutes: int = 30
    daily_drawdown_limit: float = 0.04
    weekly_drawdown_limit: float = 0.08
    atr_volatility_multiplier: float = 2.0
    extreme_volatility_multiplier: float = 3.0
    liquidation_safety_buffer: float = 3.0
    max_leverage: int = 20
    funding_extreme: float = 0.0005
    raw_rules: str = ""


@dataclass
class AgentBehavior:
    """Parsed agent behavior rules from agent_behavior.md"""
    min_confidence: float = 0.7
    agent_agreement_threshold: float = 0.6
    signal_cooldown_minutes: int = 60
    max_signals_per_hour: int = 5
    high_confidence_threshold: float = 0.8
    medium_confidence_threshold: float = 0.6
    agent_rules: Dict[str, Dict] = field(default_factory=dict)
    raw_rules: str = ""


class SkillLoader:
    """
    Loads and parses skill files from the skills directory.
    Provides structured access to trading rules, risk rules, and agent behavior.
    """
    
    def __init__(self, skills_dir: str = None):
        self.skills_dir = Path(skills_dir or SKILLS_DIR)
        self.trading_rules: Optional[TradingRules] = None
        self.risk_rules: Optional[RiskRules] = None
        self.agent_behavior: Optional[AgentBehavior] = None
        self._loaded = False
    
    def load_all(self) -> bool:
        """Load all skill files."""
        try:
            self.trading_rules = self._load_trading_rules()
            self.risk_rules = self._load_risk_rules()
            self.agent_behavior = self._load_agent_behavior()
            self._loaded = True
            logger.info("All skill files loaded successfully")
            return True
        except Exception as e:
            logger.error(f"Failed to load skill files: {e}")
            return False
    
    def _read_file(self, filename: str) -> str:
        """Read a skill file."""
        filepath = self.skills_dir / filename
        if not filepath.exists():
            logger.warning(f"Skill file not found: {filepath}")
            return ""
        
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    
    def _extract_number(self, text: str, pattern: str, default: float) -> float:
        """Extract a number from text using a regex pattern."""
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                value = match.group(1)
                # Handle percentage strings
                if '%' in value:
                    value = value.replace('%', '')
                    return float(value) / 100
                return float(value)
            except (ValueError, IndexError):
                pass
        return default
    
    def _extract_int(self, text: str, pattern: str, default: int) -> int:
        """Extract an integer from text using a regex pattern."""
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except (ValueError, IndexError):
                pass
        return default
    
    def _load_trading_rules(self) -> TradingRules:
        """Load and parse trading_rules.md"""
        content = self._read_file("trading_rules.md")
        
        rules = TradingRules(raw_rules=content)
        
        if not content:
            return rules
        
        # Parse specific values from the markdown
        rules.min_confidence = self._extract_number(
            content, r'confidence.*?(\d+\.?\d*)', 0.7
        )
        if rules.min_confidence > 1:
            rules.min_confidence /= 100
        
        rules.min_risk_reward = self._extract_number(
            content, r'risk[/\s]*reward.*?(\d+\.?\d*)', 1.5
        )
        
        rules.max_risk_per_trade = self._extract_number(
            content, r'(?:risk per trade|account risk).*?(\d+\.?\d*%?)', 0.02
        )
        
        rules.max_positions = self._extract_int(
            content, r'(?:maximum|max)\s*(\d+)\s*(?:open|concurrent|position)', 3
        )
        
        rules.max_exposure = self._extract_number(
            content, r'(?:total|portfolio).*?exposure.*?(\d+\.?\d*%?)', 0.06
        )
        
        rules.atr_sl_multiplier = self._extract_number(
            content, r'(\d+\.?\d*)x?\s*atr.*?(?:sl|stop)', 1.5
        )
        
        rules.rsi_oversold = self._extract_number(
            content, r'rsi.*?<\s*(\d+)', 25.0
        )
        
        rules.rsi_overbought = self._extract_number(
            content, r'rsi.*?>\s*(\d+)', 75.0
        )
        
        rules.funding_extreme = self._extract_number(
            content, r'funding.*?[>\<]\s*(\d+\.?\d*%?)', 0.0005
        )
        
        logger.info(f"Loaded trading rules: confidence={rules.min_confidence}, R:R={rules.min_risk_reward}")
        return rules
    
    def _load_risk_rules(self) -> RiskRules:
        """Load and parse risk_management_rules.md"""
        content = self._read_file("risk_management_rules.md")
        
        rules = RiskRules(raw_rules=content)
        
        if not content:
            return rules
        
        rules.max_risk_per_trade = self._extract_number(
            content, r'(?:risk per trade|per trade risk).*?(\d+\.?\d*%?)', 0.02
        )
        
        rules.max_exposure = self._extract_number(
            content, r'(?:total|maximum).*?exposure.*?(\d+\.?\d*%?)', 0.06
        )
        
        rules.consecutive_loss_limit = self._extract_int(
            content, r'(\d+)\s*consecutive.*?los', 3
        )
        
        rules.cooldown_minutes = self._extract_int(
            content, r'cooldown.*?(\d+)\s*minute', 30
        )
        
        rules.daily_drawdown_limit = self._extract_number(
            content, r'daily.*?drawdown.*?(\d+\.?\d*%?)', 0.04
        )
        
        rules.weekly_drawdown_limit = self._extract_number(
            content, r'weekly.*?drawdown.*?(\d+\.?\d*%?)', 0.08
        )
        
        rules.atr_volatility_multiplier = self._extract_number(
            content, r'atr.*?expand.*?(\d+\.?\d*)x', 2.0
        )
        
        rules.extreme_volatility_multiplier = self._extract_number(
            content, r'extreme.*?atr.*?>?\s*(\d+\.?\d*)x', 3.0
        )
        
        rules.liquidation_safety_buffer = self._extract_number(
            content, r'liquidation.*?(\d+\.?\d*)x', 3.0
        )
        
        rules.max_leverage = self._extract_int(
            content, r'(?:never exceed|maximum).*?(\d+)x?\s*leverage', 20
        )
        
        logger.info(f"Loaded risk rules: max_risk={rules.max_risk_per_trade}, loss_limit={rules.consecutive_loss_limit}")
        return rules
    
    def _load_agent_behavior(self) -> AgentBehavior:
        """Load and parse agent_behavior.md"""
        content = self._read_file("agent_behavior.md")
        
        behavior = AgentBehavior(raw_rules=content)
        
        if not content:
            return behavior
        
        behavior.min_confidence = self._extract_number(
            content, r'minimum.*?confidence.*?(\d+\.?\d*)', 0.7
        )
        if behavior.min_confidence > 1:
            behavior.min_confidence /= 100
        
        behavior.agent_agreement_threshold = self._extract_number(
            content, r'(\d+)%?\s*(?:agent)?\s*agreement', 0.6
        )
        if behavior.agent_agreement_threshold > 1:
            behavior.agent_agreement_threshold /= 100
        
        # Parse signal cooldown in minutes directly
        behavior.signal_cooldown_minutes = self._extract_int(
            content, r'(?:signal\s*)?cooldown[:\s]*(\d+)\s*minute', 3
        )
        
        # If not found, try parsing signals per hour format
        if behavior.signal_cooldown_minutes == 3:  # default value
            signals_per_hour = self._extract_int(
                content, r'(\d+)\s*(?:total)?\s*signals?\s*per\s*hour', 20
            )
            # Convert to minimum cooldown between signals
            if signals_per_hour > 0:
                behavior.max_signals_per_hour = signals_per_hour
        
        behavior.max_signals_per_hour = self._extract_int(
            content, r'(?:maximum|max)\s*(\d+)\s*(?:total)?\s*signals?\s*per\s*hour', 20
        )
        
        behavior.high_confidence_threshold = self._extract_number(
            content, r'high confidence.*?(\d+\.?\d*)', 0.8
        )
        if behavior.high_confidence_threshold > 1:
            behavior.high_confidence_threshold /= 100
        
        # Parse agent-specific rules
        behavior.agent_rules = self._parse_agent_specific_rules(content)
        
        logger.info(f"Loaded agent behavior: min_conf={behavior.min_confidence}, agreement={behavior.agent_agreement_threshold}")
        return behavior
    
    def _parse_agent_specific_rules(self, content: str) -> Dict[str, Dict]:
        """Parse agent-specific rules from the content."""
        agent_rules = {}
        
        # Define agent patterns to look for
        agents = [
            'MomentumAgent',
            'MeanReversionAgent', 
            'BreakoutAgent',
            'VolumeSpikeAgent',
            'FundingRateBiasAgent'
        ]
        
        for agent in agents:
            # Find the section for this agent
            pattern = rf'###\s*{agent}\s*\n(.*?)(?=###|\Z)'
            match = re.search(pattern, content, re.IGNORECASE | re.DOTALL)
            
            if match:
                section = match.group(1)
                rules = {
                    'raw_rules': section.strip(),
                    'key_indicators': [],
                    'conditions': []
                }
                
                # Extract bullet points as rules
                bullets = re.findall(r'-\s*(.+)', section)
                rules['conditions'] = [b.strip() for b in bullets]
                
                # Identify key indicators mentioned
                if 'ema' in section.lower():
                    rules['key_indicators'].append('EMA')
                if 'rsi' in section.lower():
                    rules['key_indicators'].append('RSI')
                if 'volume' in section.lower():
                    rules['key_indicators'].append('Volume')
                if 'support' in section.lower() or 'resistance' in section.lower():
                    rules['key_indicators'].append('Support/Resistance')
                if 'funding' in section.lower():
                    rules['key_indicators'].append('Funding Rate')
                
                agent_rules[agent] = rules
        
        return agent_rules
    
    def get_config_dict(self) -> Dict[str, Any]:
        """Get all loaded rules as a configuration dictionary."""
        if not self._loaded:
            self.load_all()
        
        return {
            'trading': {
                'min_confidence': self.trading_rules.min_confidence,
                'min_risk_reward': self.trading_rules.min_risk_reward,
                'max_risk_per_trade': self.trading_rules.max_risk_per_trade,
                'max_positions': self.trading_rules.max_positions,
                'max_exposure': self.trading_rules.max_exposure,
                'atr_sl_multiplier': self.trading_rules.atr_sl_multiplier,
                'rsi_oversold': self.trading_rules.rsi_oversold,
                'rsi_overbought': self.trading_rules.rsi_overbought,
                'funding_extreme': self.trading_rules.funding_extreme,
            },
            'risk': {
                'max_risk_per_trade': self.risk_rules.max_risk_per_trade,
                'max_exposure': self.risk_rules.max_exposure,
                'consecutive_loss_limit': self.risk_rules.consecutive_loss_limit,
                'cooldown_minutes': self.risk_rules.cooldown_minutes,
                'daily_drawdown_limit': self.risk_rules.daily_drawdown_limit,
                'atr_volatility_multiplier': self.risk_rules.atr_volatility_multiplier,
                'extreme_volatility_multiplier': self.risk_rules.extreme_volatility_multiplier,
                'liquidation_safety_buffer': self.risk_rules.liquidation_safety_buffer,
                'max_leverage': self.risk_rules.max_leverage,
            },
            'agents': {
                'min_confidence': self.agent_behavior.min_confidence,
                'agreement_threshold': self.agent_behavior.agent_agreement_threshold,
                'signal_cooldown_minutes': self.agent_behavior.signal_cooldown_minutes,
                'max_signals_per_hour': self.agent_behavior.max_signals_per_hour,
                'agent_rules': self.agent_behavior.agent_rules,
            }
        }
    
    def apply_to_config(self, config_module):
        """Apply loaded rules to a config module (dynamically update config.py values)."""
        if not self._loaded:
            self.load_all()
        
        # Update config module attributes
        if hasattr(config_module, 'MIN_CONFIDENCE'):
            config_module.MIN_CONFIDENCE = self.trading_rules.min_confidence
        if hasattr(config_module, 'MIN_RISK_REWARD_RATIO'):
            config_module.MIN_RISK_REWARD_RATIO = self.trading_rules.min_risk_reward
        if hasattr(config_module, 'MAX_RISK_PER_TRADE'):
            config_module.MAX_RISK_PER_TRADE = self.trading_rules.max_risk_per_trade
        if hasattr(config_module, 'MAX_CONCURRENT_POSITIONS'):
            config_module.MAX_CONCURRENT_POSITIONS = self.trading_rules.max_positions
        if hasattr(config_module, 'MAX_TOTAL_EXPOSURE'):
            config_module.MAX_TOTAL_EXPOSURE = self.trading_rules.max_exposure
        if hasattr(config_module, 'CONSECUTIVE_LOSS_LIMIT'):
            config_module.CONSECUTIVE_LOSS_LIMIT = self.risk_rules.consecutive_loss_limit
        if hasattr(config_module, 'COOLDOWN_MINUTES'):
            config_module.COOLDOWN_MINUTES = self.risk_rules.cooldown_minutes
        if hasattr(config_module, 'ATR_VOLATILITY_MULTIPLIER'):
            config_module.ATR_VOLATILITY_MULTIPLIER = self.risk_rules.atr_volatility_multiplier
        if hasattr(config_module, 'LIQUIDATION_SAFETY_BUFFER'):
            config_module.LIQUIDATION_SAFETY_BUFFER = self.risk_rules.liquidation_safety_buffer
        if hasattr(config_module, 'FUNDING_RATE_EXTREME'):
            config_module.FUNDING_RATE_EXTREME = self.risk_rules.funding_extreme
        
        logger.info("Applied skill rules to config module")


# Singleton instance
_skill_loader: Optional[SkillLoader] = None


def get_skill_loader() -> SkillLoader:
    """Get the global skill loader instance."""
    global _skill_loader
    if _skill_loader is None:
        _skill_loader = SkillLoader()
        _skill_loader.load_all()
    return _skill_loader


def reload_skills():
    """Reload all skill files."""
    global _skill_loader
    _skill_loader = SkillLoader()
    _skill_loader.load_all()
    return _skill_loader
