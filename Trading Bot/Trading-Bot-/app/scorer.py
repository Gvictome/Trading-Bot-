from typing import Dict, List
import numpy as np

class TradeScorer:
    def __init__(self, ml_model, risk_manager):
        self.ml_model = ml_model
        self.risk_manager = risk_manager

    def score_trade_setup(self, indicators: Dict, entry_price: float, stop_loss: float, targets: List[float]):
        grade, confidence, ml_analysis = self.ml_model.predict_setup_grade(indicators)
        risk_analysis = self.risk_manager.calculate_dynamic_risk(grade, confidence, indicators, ml_analysis.get("pattern_matches", []))

        risk_amount = abs(entry_price - stop_loss) if entry_price != stop_loss else max(entry_price * 0.001, 1e-6)
        rewards = [abs(t - entry_price) for t in targets]
        rr = [r / risk_amount for r in rewards] if rewards else [0]

        scores = {
            "ml_confidence_score": confidence * 100,
            "risk_reward_score": min(rr[0] * 20, 100),
            "indicator_confluence_score": self.risk_manager._calculate_confluence(indicators) * 100,
            "pattern_match_score": len(ml_analysis.get("pattern_matches", [])) * 25,
            "market_condition_score": (1 - risk_analysis["risk_score"] / 100) * 100,
            "volume_confirmation_score": self._volume_score(indicators),
            "trend_alignment_score": self._trend_score(indicators),
            "timing_score": self._timing_score(indicators),
        }

        weights = {
            "ml_confidence_score": 0.25,
            "risk_reward_score": 0.20,
            "indicator_confluence_score": 0.15,
            "pattern_match_score": 0.10,
            "market_condition_score": 0.10,
            "volume_confirmation_score": 0.08,
            "trend_alignment_score": 0.07,
            "timing_score": 0.05,
        }

        overall = sum(scores[k] * weights[k] for k in scores)
        action = self._action(overall, grade)

        return {
            "grade": grade,
            "overall_score": overall,
            "action": action,
            "scores": scores,
            "risk_analysis": risk_analysis,
            "ml_analysis": ml_analysis,
            "position_size_recommendation": self._size(overall, risk_analysis),
            "trade_management": self._mgmt(indicators, grade, overall),
        }

    def _volume_score(self, ind: Dict) -> float:
        s = 50
        if ind["volume"]["volume_spike"] == 1: s += 25
        if ind["volume"]["obv_slope"] > 0: s += 15
        if ind["volume"]["volume_ratio"] > 1.2: s += 10
        return min(s, 100)

    def _trend_score(self, ind: Dict) -> float:
        s = 0
        if ind["price_action"]["price_above_sma20"] == 1: s += 25
        if ind["price_action"]["price_above_sma50"] == 1: s += 25
        if ind["price_action"]["price_above_sma200"] == 1: s += 20
        if ind["trend"]["macd_bullish"] == 1: s += 15
        if ind["trend"]["di_bullish"] == 1: s += 15
        return s

    def _timing_score(self, ind: Dict) -> float:
        s = 50
        if ind["momentum"]["rsi"] < 30: s += 20
        if ind["volatility"]["bb_position"] > 0.9: s += 20
        if 0.4 < ind["volatility"]["bb_position"] < 0.6: s += 10
        return min(s, 100)

    def _action(self, score: float, grade: str) -> str:
        if grade == "A" and score >= 70: return "STRONG BUY - Full Position"
        elif grade == "A" and score >= 60: return "BUY - 75% Position"
        elif grade == "B" and score >= 65: return "BUY - 50% Position"
        elif grade == "C" and score >= 70: return "BUY - 25% Position"
        elif score >= 50: return "WATCH - Wait for Better Setup"
        return "PASS - Insufficient Edge"

    def _size(self, score: float, risk: Dict) -> Dict:
        base = risk["final_risk"]
        mult = 0.25
        if score >= 80: mult = 1.0
        elif score >= 70: mult = 0.75
        elif score >= 60: mult = 0.5
        return {
            "recommended_risk": base * mult,
            "position_size_percent": (base * mult) * 100,
            "confidence_level": "HIGH" if score >= 80 else "MEDIUM" if score >= 60 else "LOW",
            "size_multiplier": mult,
        }

    def _mgmt(self, ind: Dict, grade: str, score: float) -> Dict:
        atr = ind["volatility"]["atr"]
        if grade == "A" and score >= 70:
            return {"entry_strategy":"Market or aggressive limit","stop_loss_type":"Hard","stop_distance":f"{1.5*atr:.2f}","target_1":f"{2*atr:.2f} (25%)","target_2":f"{3*atr:.2f} (50%)","target_3":f"{5*atr:.2f} (25%)","trailing_stop":"After T1 trail 2x ATR","time_stop":"Exit if no profit after 5 days"}
        elif grade == "B":
            return {"entry_strategy":"Limit only","stop_loss_type":"Hard","stop_distance":f"{1.2*atr:.2f}","target_1":f"{1.5*atr:.2f} (33%)","target_2":f"{2.5*atr:.2f} (33%)","target_3":f"{4*atr:.2f} (34%)","trailing_stop":"After T1 trail 1.5x ATR","time_stop":"Exit if no profit after 3 days"}
        else:
            return {"entry_strategy":"Strict limit","stop_loss_type":"Tight","stop_distance":f"{1.0*atr:.2f}","target_1":f"{1.2*atr:.2f} (50%)","target_2":f"{2.0*atr:.2f} (50%)","target_3":"None","trailing_stop":"After T1 trail 1x ATR","time_stop":"Exit if no profit after 2 days"}
