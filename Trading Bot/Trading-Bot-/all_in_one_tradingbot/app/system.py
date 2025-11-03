from datetime import datetime
from typing import Dict, List
import pandas as pd
from .ml import MLPatternLearner
from .risk import DynamicRiskManager
from .scorer import TradeScorer
from .indicators import calculate_all_indicators

class IndicatorBasedTradingSystem:
    def __init__(self):
        self.ml = MLPatternLearner()
        self.risk = DynamicRiskManager()
        self.scorer = TradeScorer(self.ml, self.risk)

    def analyze(self, symbol:str, timeframe:str, df: pd.DataFrame)->Dict:
        ind = calculate_all_indicators(df)
        price = df["close"].iloc[-1]; atr = ind["volatility"]["atr"]
        stop = price - 1.5*atr; targets=[price+2*atr, price+3*atr, price+5*atr]
        res = self.scorer.score(ind, price, stop, targets)
        report = {
            "symbol":symbol, "timeframe":timeframe, "timestamp":datetime.now().isoformat(),
            "current_price":price, "setup_grade":res["grade"], "overall_score":res["overall_score"],
            "action":res["action"], "risk_allocation":res["risk"]["final_risk"]*100,
            "entry_zones":{"ideal_entry":price,"stop_loss":stop,"targets":targets},
            "key_indicators":{"RSI":ind["momentum"]["rsi"],"MACD":"Bullish" if ind["trend"]["macd_bullish"] else "Bearish",
                              "ATR%":ind["volatility"]["atr_percent"],"ADX":ind["trend"]["adx"]},
        }
        return report

    def train(self, rows_df: pd.DataFrame):
        self.ml.train_on_historical(rows_df)
