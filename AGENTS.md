# AGENTS.md

## Build/Run Commands
- Run bot: `python run.py`
- Install dependencies: `pip install ccxt pandas ta python-telegram-bot python-dotenv`
- No test framework configured yet. To add tests, use pytest: `pip install pytest` then `pytest` or `pytest path/to/test.py::test_name`

## Code Style Guidelines
- **Imports**: Standard library first, then third-party (ccxt, pandas, ta, telegram), then local (app.*)
- **Formatting**: 4-space indentation, blank line between class methods, double blank lines between top-level definitions
- **Types**: No type hints currently used (except telegram types); async functions for telegram handlers
- **Naming**: snake_case for functions/variables, PascalCase for classes (e.g., MarketData, ScalpAgent)
- **Classes**: Prefer classes for encapsulating related functionality (see MarketData, ScalpAgent)
- **Error handling**: Not extensively implemented; add try/except for API calls to ccxt and telegram
- **Environment**: Use python-dotenv for secrets; never commit .env file
- **Async**: Telegram handlers are async (async def); use await for message replies

You are building a production-grade crypto futures signal engine in Python.

Architecture requirements:

Backend only (FastAPI + Async engine)

Telegram signal sender

Binance Futures public market data

WebSocket for live market stream

Multi-agent modular architecture

Risk management enforced at system level

Strategy rules loaded from .md skill files

Top 20 USDT futures pairs only

No execution of trades yet — signals only

Every signal must include confidence and reasoning

SYSTEM ARCHITECTURE

Create the following layers:

1. Market Engine

Connect to Binance Futures WebSocket

Subscribe to 1m candles

Track top 20 USDT perpetual futures by volume

Maintain rolling dataframe per symbol

Update indicators in real-time

2. Indicator Engine

Must compute:

RSI (7, 14)

EMA 9 / EMA 21

VWAP

Volume spike (vs rolling average)

ATR

Funding rate

Open interest (if available)

3. Strategy Agents

Create separate agents:

MomentumAgent

MeanReversionAgent

BreakoutAgent

VolumeSpikeAgent

FundingRateBiasAgent

Each agent:

Receives structured market state

Returns:
action (BUY/SELL/HOLD)
confidence (0-1)
reasoning
suggested TP/SL levels

4. Meta Decision Agent

Combine agent outputs:

Weighted voting system

Filter low confidence

Avoid conflicting signals

Reject if risk > allowed threshold

Reject during low liquidity

Return final signal only if:

Confidence > 0.7

Risk/Reward >= 1.5

5. Risk Management Engine

Enforce globally:

Max 2% risk per trade

Max 6% total exposure

Max 3 concurrent positions

No trading during extreme volatility spikes

Stop trading after 3 consecutive losing signals

Cooldown 30 minutes after major loss

Calculate:

Position size based on margin

Liquidation safety buffer

ATR-based SL

Dynamic TP based on volatility

6. Telegram Signal Module

Send structured message:

Symbol
Direction
Entry
Stop Loss
Take Profit
Leverage suggestion
Risk %
Confidence
Agent breakdown
Reasoning

7. Logging

Store:

All signals

Rejected signals

Agent votes

Risk calculations

Timestamp

Market snapshot

📄 REQUIRED .MD RULE FILES

Create folder:

app/skills/

Create these files:

trading_rules.md
You are an institutional crypto futures trading AI.

Primary goal:
Generate high probability futures scalp and intraday signals.

Rules:
- Trade only top 20 USDT perpetual futures by volume.
- Avoid trading during extreme news spikes.
- Avoid low volume sessions.
- Minimum confidence: 0.7
- Risk/Reward minimum: 1.5
- Never exceed 2% account risk per trade.
- Maximum 3 open signals at once.
- Use ATR for SL placement.
- Use structure-based TP zones.
- Favor trend continuation when EMA9 > EMA21.
- Favor mean reversion when RSI extreme and volume spike.
- Avoid counter-trend trades during strong funding bias.
- Respect funding rate shifts.

Output strictly in JSON:
{
 "symbol": "",
 "direction": "",
 "entry": 0,
 "sl": 0,
 "tp": 0,
 "confidence": 0,
 "risk_percent": 0,
 "reasoning": "",
 "agent_votes": {}
}
risk_management_rules.md
Risk engine rules:

- Account risk per trade max 2%.
- Total exposure max 6%.
- No new trades if 3 losses in a row.
- If ATR expands 2x average, reduce position size.
- Always keep liquidation price at least 3x SL distance.
- Avoid high funding extremes > 0.05%.
agent_behavior.md
Each agent must:

- Justify decision.
- Provide confidence score.
- Not hallucinate price targets.
- Base decisions only on structured numeric inputs.
- Avoid overtrading.
🔥 CRITICAL IMPLEMENTATION REQUIREMENTS

Fully async architecture

WebSocket for live data

Structured internal state object

No hardcoded strategies in code (load rules from .md)

Agents must be modular classes

Configurable via config.py

Production-grade error handling

these rules are updated later for .md rules just use the perfect ones search for them or idk


