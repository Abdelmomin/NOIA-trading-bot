"""
Configuration module for the crypto futures signal engine.
All configurable parameters are centralized here.
"""

import os
from dotenv import load_dotenv

load_dotenv()


# Telegram Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Binance Configuration
BINANCE_WS_URL = "wss://fstream.binance.com/ws"
BINANCE_REST_URL = "https://fapi.binance.com"

# Trading Configuration
TOP_PAIRS_COUNT = 20
CANDLE_TIMEFRAME = "1m"
ROLLING_WINDOW_SIZE = 500  # Number of candles to keep in memory

# Risk Management Configuration
MAX_RISK_PER_TRADE = 0.02  # 2%
MAX_TOTAL_EXPOSURE = 0.06  # 6%
MAX_CONCURRENT_POSITIONS = 3
CONSECUTIVE_LOSS_LIMIT = 3
COOLDOWN_MINUTES = 30
ATR_VOLATILITY_MULTIPLIER = 2.0  # Reduce position if ATR expands 2x
LIQUIDATION_SAFETY_BUFFER = 3.0  # Liquidation price at least 3x SL distance
FUNDING_RATE_EXTREME = 0.0005  # 0.05%

# Signal Configuration
MIN_CONFIDENCE = 0.7
MIN_RISK_REWARD_RATIO = 1.5

# Indicator Configuration
RSI_PERIODS = [7, 14]
EMA_FAST = 9
EMA_SLOW = 21
ATR_PERIOD = 14
VWAP_PERIOD = 14
VOLUME_SPIKE_MULTIPLIER = 1.5  # Volume > 1.5x average is a spike

# Agent Weights for Meta Decision
AGENT_WEIGHTS = {
    "MomentumAgent": 0.25,
    "MeanReversionAgent": 0.20,
    "BreakoutAgent": 0.20,
    "VolumeSpikeAgent": 0.15,
    "FundingRateBiasAgent": 0.20
}

# Logging Configuration
LOG_DIR = "logs"
LOG_SIGNALS_FILE = "signals.json"
LOG_REJECTED_FILE = "rejected_signals.json"

# Skills Directory
SKILLS_DIR = "app/skills"
