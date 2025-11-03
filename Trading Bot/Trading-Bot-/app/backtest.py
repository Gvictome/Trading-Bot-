import pandas as pd
from typing import Dict, List

class BacktestEngine:
    def __init__(self, ml_model, risk_manager, scorer):
        self.ml_model = ml_model
        self.risk_manager = risk_manager
        self.scorer = scorer

    def backtest_strategy(self, historical_data: pd.DataFrame, initial_capital: float = 10000) -> Dict:
        results = {"trades": [], "equity_curve": [initial_capital], "statistics": {}}
        capital = initial_capital
        for i in range(100, len(historical_data)-20):
            window = historical_data.iloc[i-100:i]
            from .indicators import calculate_all_indicators
            ind = calculate_all_indicators(window)

            entry = window["close"].iloc[-1]
            atr = ind["volatility"]["atr"]
            stop = entry - 1.5 * atr
            targets = [entry + 2 * atr, entry + 3 * atr, entry + 5 * atr]

            ta = self.scorer.score_trade_setup(ind, entry, stop, targets)
            if ta["overall_score"] >= 60:
                risk_pct = ta["risk_analysis"]["final_risk"]
                pos = (capital * risk_pct) / max(abs(entry - stop), 1e-6)

                future = historical_data.iloc[i:i+20]
                minp = future["low"].min()
                if minp <= stop:
                    pnl = -capital * risk_pct
                    exitp = stop
                else:
                    maxp = future["high"].max()
                    if maxp >= targets[0]:
                        exitp = targets[0]
                        pnl = pos * (exitp - entry)
                    else:
                        exitp = future["close"].iloc[-1]
                        pnl = pos * (exitp - entry)

                prev_cap = capital
                capital += pnl
                results["trades"].append({
                    "date": historical_data.index[i],
                    "grade": ta["grade"],
                    "score": ta["overall_score"],
                    "entry": entry,
                    "exit": exitp,
                    "pnl": pnl,
                    "pnl_pct": (pnl / max(prev_cap, 1e-6)) * 100,
                    "risk_used": risk_pct
                })
                results["equity_curve"].append(capital)

        if results["trades"]:
            df = pd.DataFrame(results["trades"])
            wins = df[df["pnl"] > 0]; losses = df[df["pnl"] < 0]
            results["statistics"] = {
                "total_trades": int(len(df)),
                "winning_trades": int(len(wins)),
                "losing_trades": int(len(losses)),
                "win_rate": float(len(wins) / len(df)),
                "avg_win": float(wins["pnl"].mean()) if len(wins) else 0.0,
                "avg_loss": float(losses["pnl"].mean()) if len(losses) else 0.0,
                "profit_factor": float(abs(wins["pnl"].sum() / losses["pnl"].sum())) if len(losses) and losses["pnl"].sum() != 0 else 0.0,
                "total_return_pct": float((capital - initial_capital) / initial_capital * 100),
            }
        return results
