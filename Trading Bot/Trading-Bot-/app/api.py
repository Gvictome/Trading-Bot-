# app/api.py (add at top)
import os
from dotenv import load_dotenv
load_dotenv()

SAFE_MODE = os.getenv("SAFE_MODE", "true").lower() == "true"
WEBHOOK_TOKEN = os.getenv("WEBHOOK_TOKEN", "")
ACCOUNT_BALANCE = float(os.getenv("ACCOUNT_BALANCE", "5000"))

from typing import Deque, DefaultDict
from collections import defaultdict, deque
import yfinance as yf
from .broker import robinhood as rh_broker


from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import List, Dict, Any
from datetime import datetime
import pandas as pd

from .system import IndicatorBasedTradingSystem

app = FastAPI(title="Indicator Trading Bot API", version="0.1.0")
system = IndicatorBasedTradingSystem()

# Keep last ~300 bars per symbol in memory
BUFFERS: DefaultDict[str, Deque[dict]] = defaultdict(lambda: deque(maxlen=320))

def _ensure_history(symbol: str, timeframe: str):
    # If buffer is thin, fetch some history to prime it.
    # Map TV timeframe to yfinance interval (rough)
    tf_map = {"1": "1m", "3": "2m", "5": "5m", "15": "15m", "30": "30m",
              "60": "60m", "1H":"60m", "4H":"60m", "D":"1d", "1D":"1d"}
    interval = tf_map.get(timeframe.upper(), "60m")
    if len(BUFFERS[symbol]) < 200:
        hist = yf.download(symbol, period="60d", interval=interval, progress=False)
        if not hist.empty:
            for t, row in hist.tail(260).iterrows():
                BUFFERS[symbol].append({
                    "t": str(t.to_pydatetime()),
                    "o": float(row["Open"]), "h": float(row["High"]), "l": float(row["Low"]),
                    "c": float(row["Close"]), "v": float(row["Volume"])
                })

# add with your other models
class TVBar(BaseModel):
    t: datetime
    o: float; h: float; l: float; c: float; v: float

class TVPayload(BaseModel):
    symbol: str
    timeframe: str
    bars: List[TVBar]  # TV can send just one; we’ll buffer it

@app.post("/webhooks/tradingview")
def tradingview_webhook(payload: TVPayload, token: str = ""):
    # 1) Security check
    if WEBHOOK_TOKEN and token != WEBHOOK_TOKEN:
        return {"ok": False, "error": "unauthorized"}

    symbol = payload.symbol.upper()
    timeframe = payload.timeframe

    # 2) Make sure we have a reasonable history window
    _ensure_history(symbol, timeframe)

    # 3) Append the new bars
    for b in payload.bars:
        BUFFERS[symbol].append({"t": b.t.isoformat(), "o": b.o, "h": b.h, "l": b.l, "c": b.c, "v": b.v})

    # 4) Build a DataFrame of the most recent ~220 bars
    buf = list(BUFFERS[symbol])[-220:]
    if len(buf) < 100:
        return {"ok": False, "error": "not_enough_bars"}

    import pandas as pd
    df = pd.DataFrame([{"open":x["o"], "high":x["h"], "low":x["l"], "close":x["c"], "volume":x["v"]} for x in buf])

    # 5) Analyze
    report = system.analyze_setup(symbol, timeframe, df)

    # 6) Decide: place order or not
    would_trade = report["action"].startswith("BUY")
    placed = None
    errors = []

    if would_trade and not SAFE_MODE:
        try:
            # Position sizing: use recommendation * account balance (fallback) or live equity
            try:
                equity, cash = rh_broker.get_equity_and_cash()
                bankroll = equity or ACCOUNT_BALANCE
            except Exception:
                bankroll = ACCOUNT_BALANCE

            pct = report["position_sizing"]["position_size_percent"] / 100.0
            dollars = max(bankroll * pct, 10)  # never < $10

            # Place market buy
            buy = rh_broker.place_market_buy(symbol, dollars)
            placed = {"buy": buy}

            # Protective stop (use our computed stop price)
            stop_price = report["entry_zones"]["stop_loss"]
            qty = buy["order"].get("quantity") or buy.get("qty")
            qty = int(float(qty)) if qty else buy.get("qty", 0)
            if qty and stop_price:
                sl = rh_broker.place_stop_loss_sell(symbol, qty, stop_price)
                placed["stop"] = sl

            # Optional: first target limit sell
            t1 = report["trade_management"]["target_1"]
            # t1 text looks like "X.XX (25%)" → parse number
            try:
                t1_price = float(str(t1).split()[0])
                # sell, say, 25%:
                t1_qty = max(int(qty * 0.25), 1)
                lim = rh_broker.place_limit_sell(symbol, t1_qty, t1_price)
                placed["t1"] = lim
            except Exception:
                pass

        except Exception as e:
            errors.append(str(e))

    return {
        "ok": True,
        "analyzed": report,
        "executed": placed if placed else None,
        "safe_mode": SAFE_MODE,
        "errors": errors,
    }


class TrainRow(BaseModel):
    pnl_percentage: float
    indicators_at_entry: Dict[str, Dict[str, float]]

class Bar(BaseModel):
    t: datetime = Field(..., description="bar time")
    o: float; h: float; l: float; c: float; v: float

class AnalyzePayload(BaseModel):
    symbol: str
    timeframe: str
    bars: List[Bar]

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/train")
def train(rows: List[TrainRow]):
    df = pd.DataFrame([r.dict() for r in rows])
    system.ml_model.train_on_historical(df)
    return {"status": "trained", "rows": len(df), "patterns": system.ml_model.winning_patterns}

@app.post("/analyze")
def analyze(payload: AnalyzePayload):
    df = pd.DataFrame([{"open":b.o,"high":b.h,"low":b.l,"close":b.c,"volume":b.v} for b in payload.bars])
    report = system.analyze_setup(payload.symbol, payload.timeframe, df)
    return report


