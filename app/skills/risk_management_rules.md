# Risk Management Rules

## Position Sizing

### Per Trade Risk
- Maximum risk per trade: 2% of account
- Calculate position size based on stop loss distance
- Formula: Position Size = (Account * Risk%) / (Entry - SL)

### Total Exposure
- Maximum total exposure: 6% of account
- Sum of all open position risks must not exceed limit
- Reject new signals if exposure limit reached

## Loss Management

### Consecutive Losses
- Stop trading after 3 consecutive losing signals
- Enter cooldown period of 30 minutes
- Resume only after cooldown expires

### Drawdown Protection
- If daily drawdown exceeds 4%, reduce position sizes by 50%
- If weekly drawdown exceeds 8%, pause trading for 24 hours

## Volatility Adjustments

### ATR-Based Scaling
- Monitor ATR expansion vs 20-period average
- If ATR expands 2x average, reduce position size by 50%
- If ATR contracts to 0.5x average, can increase size by 25%

### Extreme Volatility
- No new trades during extreme volatility spikes
- Define extreme as ATR > 3x 20-period average
- Wait for ATR to normalize before new entries

## Liquidation Safety

### Buffer Requirements
- Liquidation price must be at least 3x SL distance
- Suggested leverage: floor(3 * SL_distance / Entry)
- Never exceed 20x leverage regardless of calculation

### Margin Monitoring
- Maintain at least 50% free margin
- Close weakest position if margin drops below 30%

## Funding Rate Risk

### Extreme Funding
- Avoid positions when funding > 0.05% or < -0.05%
- High funding indicates crowded trade
- Consider contrarian position with strong confirmation only

### Funding Direction
- Positive funding = longs pay shorts (bearish pressure)
- Negative funding = shorts pay longs (bullish pressure)
- Factor into position bias

## Risk Calculation Formula

```
risk_amount = account_balance * max_risk_percent
stop_distance = abs(entry_price - stop_loss)
position_size = risk_amount / stop_distance
leverage = min(20, floor(3 * stop_distance / entry_price * 100))
liquidation_check = stop_distance * 3 < (entry_price / leverage)
```
