from typing import Dict, List
import numpy as np

class DynamicRiskManager:
    def __init__(self, base_risk_levels: Dict[str, float] = None):
        self.base_risk = base_risk_levels or {"A": 0.20, "B": 0.135, "C": 0.10}

    def calculate_dynamic_risk(self, grade: str, confidence: float, indicators: Dict, pattern_matches: List[Dict]):
        base_risk = self.base_risk[grade]
        confidence_modifier = (confidence - 0.5) * 0.4

        confluence_score = self._calculate_confluence(indicators)
        confluence_modifier = (confluence_score - 0.5) * 0.3

        pattern_modifier = 0.0
        if pattern_matches:
            avg_consistency = float(np.mean([p["consistency"] for p in pattern_matches]))
            pattern_modifier = avg_consistency * 0.2

        market_modifier = self._assess_market_conditions(indicators)

        total = 1 + confidence_modifier + confluence_modifier + pattern_modifier + market_modifier
        final_risk = base_risk * total

        max_risk = {"A": 0.25, "B": 0.18, "C": 0.12}
        min_risk = {"A": 0.10, "B": 0.07, "C": 0.05}
        final_risk = max(min_risk[grade], min(final_risk, max_risk[grade]))

        return {
            "base_risk": base_risk,
            "final_risk": final_risk,
            "risk_percentage": final_risk * 100,
            "modifiers": {
                "confidence": confidence_modifier,
                "confluence": confluence_modifier,
                "pattern": pattern_modifier,
                "market": market_modifier,
            },
            "risk_score": self._calculate_risk_score(indicators),
            "suggested_position_sizing": self._suggest_position_sizing(final_risk, indicators),
        }

    def _calculate_confluence(self, ind: Dict) -> float:
        checks = [
            ind["momentum"]["rsi"] > 40 and ind["momentum"]["rsi"] < 70,
            ind["trend"]["macd_bullish"] == 1,
            ind["trend"]["adx_strong"] == 1,
            ind["price_action"]["price_above_sma20"] == 1,
            ind["volume"]["volume_ratio"] > 1,
            0.3 < ind["volatility"]["bb_position"] < 0.7,
            ind["volume"]["obv_slope"] > 0,
            ind["trend"]["di_bullish"] == 1,
        ]
        return sum(checks) / len(checks)

    def _assess_market_conditions(self, ind: Dict) -> float:
        m = 0.0
        if ind["volatility"]["atr_percent"] > 3:
            m -= 0.1
        elif ind["volatility"]["atr_percent"] < 1:
            m += 0.05
        if ind["trend"]["adx"] > 40:
            m += 0.1
        elif ind["trend"]["adx"] < 20:
            m -= 0.05
        if ind["volume"]["volume_spike"] == 1:
            m += 0.05
        return m

    def _calculate_risk_score(self, ind: Dict) -> float:
        risk = 0.0
        risk += min(ind["volatility"]["atr_percent"] / 5, 1) * 30
        if ind["momentum"]["rsi"] > 70:
            risk += 20
        elif ind["momentum"]["rsi"] < 30:
            risk += 15
        else:
            risk += 5
        risk += 15 if ind["trend"]["adx_strong"] == 0 else 5
        risk += 20 if ind["volume"]["volume_ratio"] < 0.5 else 5
        return risk

    def _suggest_position_sizing(self, risk_pct: float, ind: Dict) -> Dict:
        atr = ind["volatility"]["atr"]
        return {
            "risk_per_trade": risk_pct,
            "suggested_stop_distance_atr": 1.5,
            "suggested_stop_price": f"Entry - {1.5 * atr:.2f}",
            "suggested_target_1": f"Entry + {2 * atr:.2f}",
            "suggested_target_2": f"Entry + {3 * atr:.2f}",
            "suggested_target_3": f"Entry + {5 * atr:.2f}",
            "position_scaling": {
                "full_position": risk_pct,
                "half_position": risk_pct * 0.5,
                "quarter_position": risk_pct * 0.25,
            },
        }
