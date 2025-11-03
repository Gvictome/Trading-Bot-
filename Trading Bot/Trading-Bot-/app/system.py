from datetime import datetime
from typing import Dict, List
import pandas as pd

from .ml import MLPatternLearner
from .risk import DynamicRiskManager
from .scorer import TradeScorer
from .indicators import calculate_all_indicators
from .backtest import BacktestEngine

class IndicatorBasedTradingSystem:
    def __init__(self, config: Dict = None):
        self.config = config or {}
        self.ml_model = MLPatternLearner()
        self.risk_manager = DynamicRiskManager({"A":0.20,"B":0.135,"C":0.10})
        self.scorer = TradeScorer(self.ml_model, self.risk_manager)
        self.backtest_engine = BacktestEngine(self.ml_model, self.risk_manager, self.scorer)

    def analyze_setup(self, symbol: str, timeframe: str, price_data: pd.DataFrame) -> Dict:
        ind = calculate_all_indicators(price_data)
        current_price = price_data["close"].iloc[-1]
        atr = ind["volatility"]["atr"]
        stop_loss = current_price - 1.5 * atr
        targets = [current_price + 2 * atr, current_price + 3 * atr, current_price + 5 * atr]

        ta = self.scorer.score_trade_setup(ind, current_price, stop_loss, targets)

        report = {
            "symbol": symbol,
            "timeframe": timeframe,
            "timestamp": datetime.now().isoformat(),
            "current_price": current_price,
            "setup_grade": ta["grade"],
            "overall_score": ta["overall_score"],
            "action": ta["action"],
            "confidence": ta["ml_analysis"]["ml_probabilities"],
            "risk_allocation": ta["risk_analysis"]["final_risk"] * 100,
            "position_sizing": ta["position_size_recommendation"],
            "entry_zones": {
                "ideal_entry": current_price,
                "max_entry": current_price * 1.005,
                "stop_loss": stop_loss,
                "targets": targets
            },
            "trade_management": ta["trade_management"],
            "key_indicators": {
                "RSI": ind["momentum"]["rsi"],
                "MACD": "Bullish" if ind["trend"]["macd_bullish"] else "Bearish",
                "Volume": f"{ind['volume']['volume_ratio']:.2f}x avg",
                "ATR": f"{ind['volatility']['atr_percent']:.2f}%",
                "BB_Position": f"{ind['volatility']['bb_position']:.2f}",
                "Trend_Strength": ind["trend"]["adx"]
            },
            "pattern_matches": ta["ml_analysis"].get("pattern_matches", []),
            "risk_warnings": self._risk_warnings(ind, ta),
            "score_breakdown": ta["scores"]
        }
        return report

    def _risk_warnings(self, ind: Dict, analysis: Dict) -> List[str]:
        warns = []
        if ind["momentum"]["rsi"] > 70: warns.append("RSI Overbought - wait for pullback")
        if ind["volatility"]["atr_percent"] > 3: warns.append("High Volatility - consider smaller size")
        if ind["volume"]["volume_ratio"] < 0.5: warns.append("Low Volume - liquidity risk")
        if ind["trend"]["adx"] < 20: warns.append("Weak Trend - choppy conditions likely")
        if ind["momentum"]["rsi"] > 60 and not ind["trend"]["macd_bullish"]:
            warns.append("Bearish Divergence - momentum weakening")
        return warns
