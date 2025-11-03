import numpy as np
import pandas as pd
from typing import Dict, List, Tuple
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier

from .feature_map import FeatureVectorizer

class MLPatternLearner:
    def __init__(self, feature_map_path: str = "models/feature_order.json"):
        self.vec = FeatureVectorizer(path=feature_map_path)
        self.pipe_a = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.pipe_b = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.pipe_c = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.fitted = False
        self.winning_patterns = {}

    def prepare_features(self, indicators: Dict[str, Dict[str, float]]):
        return self.vec.transform(indicators)

    def train_on_historical(self, historical_trades: pd.DataFrame):
        if len(historical_trades) == 0:
            raise ValueError("No trades to train on")

        # fit feature order from first row
        self.vec.fit(historical_trades.iloc[0]["indicators_at_entry"])

        X, yA, yB, yC = [], [], [], []
        for _, tr in historical_trades.iterrows():
            feats = self.prepare_features(tr["indicators_at_entry"])[0]
            X.append(feats)
            r = tr["pnl_percentage"]
            yA.append(1 if r > 5 else 0)
            yB.append(1 if 2 <= r <= 5 else 0)
            yC.append(1 if 0 <= r < 2 else 0)

        X = np.array(X)
        self.pipe_a.fit(X, yA)
        self.pipe_b.fit(X, yB)
        self.pipe_c.fit(X, yC)

        self._identify_winning_patterns(historical_trades)
        self.fitted = True

    def _identify_winning_patterns(self, trades: pd.DataFrame):
        wins = trades[trades["pnl_percentage"] > 0]
        patterns = {"momentum_trend": [], "volume_breakout": [], "mean_reversion": [], "trend_following": []}
        for _, tr in wins.iterrows():
            ind = tr["indicators_at_entry"]
            if (ind["momentum"]["rsi"] > 50 and ind["trend"]["macd_bullish"] and ind["trend"]["adx_strong"]):
                patterns["momentum_trend"].append(tr["pnl_percentage"])
            if (ind["volume"]["volume_spike"] and ind["volatility"]["bb_position"] > 0.8):
                patterns["volume_breakout"].append(tr["pnl_percentage"])
            if (ind["momentum"]["rsi_oversold"] and ind["volatility"]["bb_position"] < 0.2):
                patterns["mean_reversion"].append(tr["pnl_percentage"])
            if (ind["price_action"]["price_above_sma20"] and ind["price_action"]["price_above_sma50"] and ind["trend"]["di_bullish"]):
                patterns["trend_following"].append(tr["pnl_percentage"])
        self.winning_patterns = {}
        for name, res in patterns.items():
            if res:
                self.winning_patterns[name] = {
                    "count": len(res),
                    "avg_profit": float(np.mean(res)),
                    "win_rate": float(len([r for r in res if r > 0]) / len(res)),
                    "max_profit": float(np.max(res)),
                    "consistency": float(1 - (np.std(res) / np.mean(res) if np.mean(res) > 0 else 1))
                }

    def _check_pattern_matches(self, ind: Dict) -> List[Dict]:
        m = []
        if (ind["momentum"]["rsi"] > 50 and ind["trend"]["macd_bullish"] and ind["trend"]["adx_strong"]):
            if "momentum_trend" in self.winning_patterns:
                m.append({"pattern": "momentum_trend", **self.winning_patterns["momentum_trend"]})
        if (ind["volume"]["volume_spike"] and ind["volatility"]["bb_position"] > 0.8):
            if "volume_breakout" in self.winning_patterns:
                m.append({"pattern": "volume_breakout", **self.winning_patterns["volume_breakout"]})
        return m

    def _get_key_indicators(self, ind: Dict, grade: str) -> Dict:
        if grade == "A":
            return {
                "trend_strength": ind["trend"]["adx"],
                "momentum": ind["momentum"]["rsi"],
                "volume_confirmation": ind["volume"]["volume_ratio"],
                "volatility": ind["volatility"]["atr_percent"]
            }
        elif grade == "B":
            return {
                "price_action": ind["price_action"]["price_above_sma20"],
                "macd_signal": ind["trend"]["macd_bullish"],
                "volume_trend": ind["volume"]["obv_slope"],
                "bb_position": ind["volatility"]["bb_position"]
            }
        else:
            return {
                "oversold": ind["momentum"]["rsi_oversold"],
                "support_level": ind["structure"]["s1"],
                "volume": ind["volume"]["volume"],
                "pattern": 0
            }

    def predict_setup_grade(self, indicators: Dict[str, Dict[str, float]]):
        if not self.fitted:
            raise RuntimeError("Model not trained. Call /train first.")
        X = self.prepare_features(indicators)
        prob_a = float(self.pipe_a.predict_proba(X)[0,1])
        prob_b = float(self.pipe_b.predict_proba(X)[0,1])
        prob_c = float(self.pipe_c.predict_proba(X)[0,1])
        probs = {"A": prob_a, "B": prob_b, "C": prob_c}
        grade = max(probs, key=probs.get)
        confidence = probs[grade]
        matches = self._check_pattern_matches(indicators)
        if matches:
            best = max(matches, key=lambda x: x["consistency"])
            confidence = float((confidence + best["consistency"]) / 2)
        return grade, confidence, {"ml_probabilities": probs, "pattern_matches": matches, "key_indicators": self._get_key_indicators(indicators, grade)}
