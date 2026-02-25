from ta.momentum import RSIIndicator


class ScalpAgent:

    def analyze(self, df):

        rsi_indicator = RSIIndicator(close=df["close"], window=7)
        df["rsi"] = rsi_indicator.rsi()

        latest_rsi = df["rsi"].iloc[-1]
        latest_price = df["close"].iloc[-1]

        if latest_rsi < 30:
            action = "BUY"
        elif latest_rsi > 70:
            action = "SELL"
        else:
            action = "HOLD"

        return {
            "price": round(latest_price, 2),
            "rsi": round(latest_rsi, 2),
            "action": action
        }