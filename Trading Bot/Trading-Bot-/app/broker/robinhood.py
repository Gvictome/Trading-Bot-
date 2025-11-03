# app/broker/robinhood.py
import os, time
import robin_stocks.robinhood as rh
import pyotp

RH_USERNAME = os.getenv("RH_USERNAME")
RH_PASSWORD = os.getenv("RH_PASSWORD")
RH_TOTP     = os.getenv("RH_TOTP")   # base32 secret from your authenticator (recommended)

def login():
    # Use TOTP so it works headless
    if not RH_USERNAME or not RH_PASSWORD:
        raise RuntimeError("Robinhood creds missing. Set RH_USERNAME and RH_PASSWORD in .env")
    if RH_TOTP:
        code = pyotp.TOTP(RH_TOTP).now()
        rh.login(username=RH_USERNAME, password=RH_PASSWORD, mfa_code=code, store_session=True)
    else:
        # Falls back to SMS prompt in terminal (annoying for automation)
        rh.login(username=RH_USERNAME, password=RH_PASSWORD, store_session=True)

def get_equity_and_cash():
    prof = rh.profiles.load_portfolio_profile()
    equity = float(prof.get("equity") or 0)
    acc   = rh.profiles.load_account_profile()
    cash  = float(acc.get("cash") or acc.get("portfolio_cash") or 0)
    return equity, cash

def last_price(symbol: str) -> float:
    px = rh.stocks.get_latest_price(symbol)[0]
    return float(px)

def place_market_buy(symbol: str, dollars: float):
    login()
    quote = last_price(symbol)
    qty = max(int(dollars // max(quote, 0.01)), 1)
    order = rh.orders.order_buy_market(symbol, qty, timeInForce="gfd", extendedHours=False)
    return {"symbol": symbol, "qty": qty, "price_est": quote, "order": order}

def place_stop_loss_sell(symbol: str, qty: int, stop_price: float):
    login()
    order = rh.orders.order_sell_stop_loss(
        symbol, qty, stop_price=round(float(stop_price), 2), timeInForce="gfd", extendedHours=False
    )
    return order

def place_limit_sell(symbol: str, qty: int, limit_price: float):
    login()
    order = rh.orders.order_sell_limit(
        symbol, qty, limit_price=round(float(limit_price), 2), timeInForce="gfd", extendedHours=False
    )
    return order
