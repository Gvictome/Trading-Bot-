from fastapi import FastAPI
from fastapi import Query
from pydantic import BaseModel, Field
from typing import List, Dict, Any
from datetime import datetime
import os
from dotenv import load_dotenv
load_dotenv()
from uuid import uuid4
from pathlib import Path
import threading, time as _time


import pandas as pd
import yfinance as yf
from collections import defaultdict, deque
from typing import Deque, DefaultDict

from .system import IndicatorBasedTradingSystem
from .config import load_config, save_config
from .broker import robinhood as rh

app = FastAPI(title="All-in-One Trading Bot", version="0.2.0")
system = IndicatorBasedTradingSystem()
CFG = load_config()

WATCH_PATH = Path("data/auto_watch.json")
WATCH_PATH.parent.mkdir(parents=True, exist_ok=True)
_watch_lock = threading.Lock()
_stop_event = threading.Event()

def _load_watch():
    if WATCH_PATH.exists():
        try:
            return json.loads(WATCH_PATH.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def _save_watch(items):
    with _watch_lock:
        WATCH_PATH.write_text(json.dumps(items, indent=2), encoding="utf-8")


BUFFERS: DefaultDict[str, Deque[dict]] = defaultdict(lambda: deque(maxlen=360))

class TrainRow(BaseModel):
    pnl_percentage: float
    indicators_at_entry: Dict[str, Dict[str, float]]

class Bar(BaseModel):
    t: datetime
    o: float; h: float; l: float; c: float; v: float

class AnalyzePayload(BaseModel):
    symbol: str
    timeframe: str
    bars: List[Bar]

class TVPayload(BaseModel):
    symbol: str
    timeframe: str
    bars: List[Bar]

class TVOptionAuto(BaseModel):
    kind: str = "options_order"
    symbol: str
    expiration: str         # "YYYY-MM-DD"
    strike: float
    otype: str              # "call" | "put"
    qty: int = 1
    entry_type: str = "market"     # "market" | "limit"
    entry_limit: float | None = None
    tp: float | None = None         # per-contract limit to take profit
    sl: float | None = None         # per-contract limit to stop loss (not native stop; we will sell at limit)


class StockOrder(BaseModel):
    symbol: str
    dollars: float = Field(..., gt=0)

class OptionOrder(BaseModel):
    symbol: str
    expiration: str
    strike: float
    option_type: str  # "call" or "put"
    quantity: int = Field(..., gt=0)
    limit_price: float = Field(..., gt=0)

def _monitor_loop():
    while not _stop_event.is_set():
        try:
            if not CFG.get("auto_options_exit", False):
                _time.sleep(1)
                continue

            items = _load_watch()
            if not items:
                _time.sleep(1)
                continue

            changed = False
            for w in list(items):
                try:
                    mark = rh.get_option_mark(w["symbol"], w["expiration"], w["strike"], w["otype"])
                    if mark is None:
                        continue

                    must_sell = False
                    sell_reason = None
                    if w.get("tp") is not None and mark >= float(w["tp"]):
                        must_sell = True; sell_reason = "tp"
                    if w.get("sl") is not None and mark <= float(w["sl"]):
                        must_sell = True; sell_reason = sell_reason or "sl"

                    if must_sell and not CFG.get("safe_mode", True):
                        # sell at TP for tp-hit; for sl-hit, use sl as limit (can also bias a bit higher to improve fill)
                        limit_px = float(w["tp"] if sell_reason == "tp" else w["sl"])
                        try:
                            rh.sell_option_limit(
                                symbol=w["symbol"], expiration=w["expiration"],
                                strike=w["strike"], option_type=w["otype"],
                                quantity=int(w["qty"]), limit_price=limit_px
                            )
                            items.remove(w)
                            changed = True
                        except Exception:
                            # keep it for next loop
                            pass
                except Exception:
                    pass

            if changed:
                _save_watch(items)

        except Exception:
            pass

        _time.sleep(int(CFG.get("poll_seconds", 15)))


def _ensure_history(symbol: str, timeframe: str):
    tf_map = {"1":"1m","3":"2m","5":"5m","15":"15m","30":"30m","60":"60m","1H":"60m","4H":"60m","D":"1d","1D":"1d"}
    interval = tf_map.get(timeframe.upper(), "60m")
    if len(BUFFERS[symbol]) < 200:
        hist = yf.download(symbol, period="60d", interval=interval, progress=False)
        if not hist.empty:
            for t, row in hist.tail(260).iterrows():
                BUFFERS[symbol].append({"t": str(t.to_pydatetime()), "o": float(row["Open"]), "h": float(row["High"]),
                                        "l": float(row["Low"]), "c": float(row["Close"]), "v": float(row["Volume"])})


# --- NEW: TradingView Options Order webhook ---
class TVOptionOrder(BaseModel):
    kind: str = "options_order"
    symbol: str
    timeframe: str = "60"
    expiration: str  # "YYYY-MM-DD"
    strike: float
    otype: str       # "call" or "put"
    qty: int = 1
    entry_type: str = "market"   # "market" | "limit"
    entry_limit: float | None = None
    tp: float | None = None      # take-profit limit (per contract)
    sl: float | None = None      # stop-loss trigger (per contract) -> we will CLOSE on next webhook or UI action

@app.post("/webhooks/tradingview_options")
def tradingview_options_webhook(payload: TVOptionOrder, token: str = ""):
    if CFG.get("supersecretstring") and token != CFG["supersecretstring"]:
        return {"ok": False, "error": "unauthorized"}

    if CFG.get("safe_mode", True):
        return {"ok": False, "error": "safe_mode"}

    # Place entry
    placed = {}
    try:
        if payload.entry_type.lower() == "limit" and payload.entry_limit:
            placed["buy"] = rh.buy_option_limit(
                symbol=payload.symbol.upper(),
                expiration=payload.expiration,
                strike=payload.strike,
                option_type=payload.otype,
                quantity=payload.qty,
                limit_price=payload.entry_limit,
            )
        else:
            # "market" = use a lenient limit as a pseudo-market (Robinhood options require limit)
            pseudo_mkt = float(payload.entry_limit or 10.00)  # large enough to likely fill (YOU CAN TUNE THIS)
            placed["buy"] = rh.buy_option_limit(
                symbol=payload.symbol.upper(),
                expiration=payload.expiration,
                strike=payload.strike,
                option_type=payload.otype,
                quantity=payload.qty,
                limit_price=pseudo_mkt,
            )

        # Immediately place TP limit sell if provided
        if payload.tp:
            placed["tp"] = rh.sell_option_limit(
                symbol=payload.symbol.upper(),
                expiration=payload.expiration,
                strike=payload.strike,
                option_type=payload.otype,
                quantity=payload.qty,
                limit_price=float(payload.tp),
            )

        # For stop-loss: create a second TradingView alert that calls /options/sell with a lower limit,
        # or close from the UI Orders tab. (Robinhood does not support true stop for options.)
    except Exception as e:
        return {"ok": False, "error": str(e), "executed": placed or None}

    return {"ok": True, "executed": placed}

@app.post("/webhooks/tradingview_options_auto")
def tradingview_options_auto(payload: TVOptionAuto, token: str = ""):
    if CFG.get("webhook_token") and token != CFG["webhook_token"]:
        return {"ok": False, "error": "unauthorized"}
    if CFG.get("safe_mode", True):
        return {"ok": False, "error": "safe_mode"}
    if not CFG.get("auto_place_options", False):
        return {"ok": False, "error": "auto_place_options_disabled"}

    placed = {}
    try:
        # limit price to send
        if payload.entry_type.lower() == "limit" and payload.entry_limit:
            lpx = float(payload.entry_limit)
        else:
            # pseudo-market: a generous limit you choose; test small first!
            lpx = float(payload.entry_limit or 10.00)

        placed["buy"] = rh.buy_option_limit(
            symbol=payload.symbol.upper(),
            expiration=payload.expiration,
            strike=float(payload.strike),
            option_type=payload.otype,
            quantity=int(payload.qty),
            limit_price=lpx,
        )

        # If TP/SL provided, register in auto-watch
        if payload.tp or payload.sl:
            items = _load_watch()
            items.append({
                "id": str(uuid4()),
                "symbol": payload.symbol.upper(),
                "expiration": payload.expiration,
                "strike": float(payload.strike),
                "otype": payload.otype.lower(),
                "qty": int(payload.qty),
                "tp": float(payload.tp) if payload.tp else None,
                "sl": float(payload.sl) if payload.sl else None,
                "created_at": datetime.now().isoformat()
            })
            _save_watch(items)
    except Exception as e:
        return {"ok": False, "error": str(e), "executed": placed or None}

    return {"ok": True, "executed": placed}


@app.get("/health")
def health(): return {"status":"ok","safe_mode": CFG.get("safe_mode", True)}

@app.get("/config")
def get_config(): return CFG

@app.post("/config")
def set_config(cfg: Dict[str, Any]):
    global CFG
    CFG.update(cfg); save_config(CFG); return CFG

@app.post("/train")
def train(rows: List[TrainRow]):
    df = pd.DataFrame([r.dict() for r in rows])
    system.train(df); return {"status":"trained", "rows": len(df)}

@app.post("/train/mock")
def train_mock():
    import numpy as np
    from .indicators import calculate_all_indicators
    n=260; np.random.seed(42)
    price = 100 + np.cumsum(np.random.randn(n))
    high = price + np.random.rand(n); low = price - np.random.rand(n)
    openp = price + np.random.randn(n)*0.2; close = price + np.random.randn(n)*0.2
    vol = np.random.randint(1_000_000, 5_000_000, size=n)
    df = pd.DataFrame({"open":openp,"high":high,"low":low,"close":close,"volume":vol})
    rows=[]
    for i in range(120, n, 5):
        win = df.iloc[:i].tail(200)
        ind = calculate_all_indicators(win)
        pnl = float(np.random.uniform(-3,8) + (3 if (ind["momentum"]["rsi"]>50 and ind["trend"]["macd_bullish"]) else -1))
        rows.append({"pnl_percentage": round(pnl,2), "indicators_at_entry": ind})
    system.train(pd.DataFrame(rows))
    return {"status":"trained-mock", "rows": len(rows)}

@app.get("/automation/watchlist")
def automation_watchlist():
    return {"ok": True, "items": _load_watch()}

class WatchId(BaseModel):
    id: str

@app.post("/automation/watchlist/cancel")
def automation_watch_cancel(wid: WatchId):
    items = _load_watch()
    new_items = [x for x in items if x["id"] != wid.id]
    if len(new_items) == len(items):
        return {"ok": False, "error": "not_found"}
    _save_watch(new_items)
    return {"ok": True, "cancelled": wid.id}



@app.post("/analyze")
def analyze(payload: AnalyzePayload):
    df = pd.DataFrame([{"open":b.o,"high":b.h,"low":b.l,"close":b.c,"volume":b.v} for b in payload.bars])
    return system.analyze(payload.symbol, payload.timeframe, df)

@app.post("/webhooks/tradingview")
def tradingview_webhook(payload: TVPayload, token: str = ""):
    if CFG.get("supersecretstring") and token != CFG["supersecretstring"]:
        return {"ok": False, "error": "unauthorized"}
    symbol = payload.symbol.upper(); timeframe = payload.timeframe
    _ensure_history(symbol, timeframe)
    for b in payload.bars:
        BUFFERS[symbol].append({"t": b.t.isoformat(), "o": b.o, "h": b.h, "l": b.l, "c": b.c, "v": b.v})
    buf = list(BUFFERS[symbol])[-220:]
    if len(buf) < 100: return {"ok": False, "error": "not_enough_bars"}
    df = pd.DataFrame([{"open":x["o"],"high":x["h"],"low":x["l"],"close":x["c"],"volume":x["v"]} for x in buf])
    report = system.analyze(symbol, timeframe, df)

    placed=None; errors=[]
    if report["action"].startswith("BUY") and not CFG.get("safe_mode", True) and CFG.get("auto_trade_on_webhook", False):
        try:
            try:
                equity, cash = rh.get_equity_cash()
                bankroll = equity or CFG.get("account_balance", 1000.0)
            except Exception:
                bankroll = CFG.get("account_balance", 1000.0)
            pct = report["risk_allocation"]/100.0
            raw = bankroll * pct
            lo = CFG.get("min_dollars_per_trade", 10.0); hi = CFG.get("max_dollars_per_trade", 25.0)
            dollars = max(lo, min(raw, hi))
            placed = {"buy": rh.buy_stock_dollars(symbol, dollars)}
        except Exception as e:
            errors.append(str(e))

    return {"ok": True, "analyzed": report, "executed": placed, "safe_mode": CFG.get("safe_mode", True), "errors": errors}

@app.post("/stocks/buy")
def buy_stock(order: StockOrder):
    if CFG.get("safe_mode", True): return {"ok": False, "error":"safe_mode"}
    dollars = max(CFG.get("min_dollars_per_trade",10.0), min(order.dollars, CFG.get("max_dollars_per_trade",25.0)))
    res = rh.buy_stock_dollars(order.symbol.upper(), dollars)
    return {"ok": True, "order": res}

@app.post("/stocks/sell")
def sell_stock(order: StockOrder):
    if CFG.get("safe_mode", True): return {"ok": False, "error":"safe_mode"}
    dollars = max(CFG.get("min_dollars_per_trade",10.0), min(order.dollars, CFG.get("max_dollars_per_trade",25.0)))
    res = rh.sell_stock_dollars(order.symbol.upper(), dollars)
    return {"ok": True, "order": res}

@app.post("/options/buy")
def buy_option(opt: OptionOrder):
    if CFG.get("safe_mode", True): return {"ok": False, "error":"safe_mode"}
    res = rh.buy_option_limit(opt.symbol.upper(), opt.expiration, opt.strike, opt.option_type, opt.quantity, opt.limit_price)
    return {"ok": True, "order": res}

@app.post("/options/sell")
def sell_option(opt: OptionOrder):
    if CFG.get("safe_mode", True): return {"ok": False, "error":"safe_mode"}
    res = rh.sell_option_limit(opt.symbol.upper(), opt.expiration, opt.strike, opt.option_type, opt.quantity, opt.limit_price)
    return {"ok": True, "order": res}


MONITOR_THREAD = None

@app.on_event("startup")
def _on_start():
    global MONITOR_THREAD
    if MONITOR_THREAD is None:
        MONITOR_THREAD = threading.Thread(target=_monitor_loop, daemon=True)
        MONITOR_THREAD.start()
