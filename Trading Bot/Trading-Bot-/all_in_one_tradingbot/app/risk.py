from typing import Dict
class DynamicRiskManager:
    def __init__(self): self.base = {"A":0.20,"B":0.135,"C":0.10}
    def _confluence(self, ind: Dict)->float:
        checks = [
            ind["momentum"]["rsi"]>40 and ind["momentum"]["rsi"]<70,
            ind["trend"]["macd_bullish"]==1, ind["trend"]["adx_strong"]==1,
            ind["price_action"]["price_above_sma20"]==1, ind["volume"]["volume_ratio"]>1,
            0.3<ind["volatility"]["bb_position"]<0.7, ind["volume"]["obv_slope"]>0, ind["trend"]["di_bullish"]==1
        ]; return sum(checks)/len(checks)
    def calculate(self, grade:str, conf:float, ind:Dict):
        base=self.base[grade]; conf_m=(conf-0.5)*0.4; confl=self._confluence(ind); confl_m=(confl-0.5)*0.3
        market_m=0.0
        if ind["volatility"]["atr_percent"]>3: market_m-=0.1
        elif ind["volatility"]["atr_percent"]<1: market_m+=0.05
        if ind["trend"]["adx"]>40: market_m+=0.1
        elif ind["trend"]["adx"]<20: market_m-=0.05
        if ind["volume"]["volume_spike"]==1: market_m+=0.05
        total=1+conf_m+confl_m+market_m; final=base*total
        final=max({"A":0.10,"B":0.07,"C":0.05}[grade], min(final, {"A":0.25,"B":0.18,"C":0.12}[grade]))
        return {"final_risk":final,"risk_percentage":final*100,"confluence":confl}
