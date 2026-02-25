import ccxt
import pandas as pd


class MarketData:

    def __init__(self):
        self.exchange = ccxt.binance()

    def get_candles(self, symbol="BTC/USDT", timeframe="1m", limit=100):
        candles = self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)

        df = pd.DataFrame(candles, columns=[
            "timestamp", "open", "high", "low", "close", "volume"
        ])

        return df