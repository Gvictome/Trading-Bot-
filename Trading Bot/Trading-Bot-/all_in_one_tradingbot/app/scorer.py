from typing import Dict, List
class TradeScorer:
    def __init__(self, ml, risk): self.ml=ml; self.risk=risk
    def score(self, ind:Dict, entry:float, stop:float, targets:List[float]):
        g, conf, ml_info = self.ml.predict_setup_grade(ind)
        ra = self.risk.calculate(g, conf, ind)
        risk_amt = max(abs(entry-stop), 1e-6); rr = max(abs(targets[0]-entry)/risk_amt, 0)
        score = conf*100*0.25 + min(rr*20, 100)*0.20 + ra["confluence"]*100*0.15 + (1 - (ind["volatility"]["atr_percent"]/5 if ind["volatility"]["atr_percent"]<5 else 1))*0.10*100 + 30
        action = "PASS - Insufficient Edge"
        if g=="A" and score>=70: action="STRONG BUY - Full Position"
        elif g=="A" and score>=60: action="BUY - 75% Position"
        elif g=="B" and score>=65: action="BUY - 50% Position"
        elif g=="C" and score>=70: action="BUY - 25% Position"
        elif score>=50: action="WATCH - Wait for Better Setup"
        return {"grade":g,"overall_score":score,"action":action,"ml":ml_info,"risk":ra}
