# Agent Behavior Rules

## General Principles

### Decision Making
- Each agent must justify every decision with clear reasoning
- Provide confidence score between 0 and 1
- Never hallucinate or fabricate price targets
- Base all decisions only on structured numeric inputs

### Output Requirements
- Action: BUY, SELL, or HOLD
- Confidence: 0.0 to 1.0 (minimum 0.7 to generate signal)
- Reasoning: Clear explanation of decision factors
- TP/SL Levels: Calculated from ATR and structure

## Agent-Specific Rules

### MomentumAgent
- Focus on trend strength and direction
- Use EMA9/EMA21 crossovers
- Confirm with RSI momentum
- Higher confidence in strong trends

### MeanReversionAgent
- Focus on oversold/overbought conditions
- RSI < 25 or > 75 required
- Volume spike confirmation needed
- Avoid during strong trends

### BreakoutAgent
- Identify key support/resistance levels
- Look for volume confirmation on breaks
- Avoid false breakouts (wait for retest)
- Higher confidence with higher volume

### VolumeSpikeAgent
- Monitor volume vs 20-period average
- Spike = volume > 1.5x average
- Interpret spike direction with price
- Confirm with other indicators

### FundingRateBiasAgent
- Track funding rate direction
- Extreme positive = potential short
- Extreme negative = potential long
- Use as filter, not primary signal

## Overtrading Prevention

### Signal Frequency
- Signal cooldown: 3 minutes per symbol
- Maximum 20 total signals per hour
- Quality over quantity always

### Conflicting Signals
- If agents disagree significantly, HOLD
- Require at least 60% agent agreement
- Weight by agent confidence

## Confidence Scoring

### High Confidence (0.8-1.0)
- Multiple indicators align
- Strong volume confirmation
- Clear trend or reversal pattern
- No conflicting signals

### Medium Confidence (0.6-0.8)
- Most indicators align
- Adequate volume
- Minor conflicts resolved
- Single timeframe confirmation

### Low Confidence (0.0-0.6)
- Mixed signals
- Low volume
- Conflicting indicators
- Avoid generating signals

## Agent Output Format

```json
{
  "agent": "AgentName",
  "action": "BUY|SELL|HOLD",
  "confidence": 0.0,
  "reasoning": "Clear explanation",
  "suggested_entry": 0.0,
  "suggested_sl": 0.0,
  "suggested_tp": 0.0
}
```
