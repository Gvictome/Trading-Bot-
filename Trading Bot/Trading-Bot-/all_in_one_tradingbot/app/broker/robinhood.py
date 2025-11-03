import os, time
import robin_stocks.robinhood as rh
from robin_stocks.robinhood import options as r_opts
import pyotp

def _login():
    u=os.getenv("RH_USERNAME"); p=os.getenv("RH_PASSWORD"); t=os.getenv("RH_TOTP")
    if not u or not p: raise RuntimeError("Robinhood creds missing in .env")
    if t:
        code = pyotp.TOTP(t).now()
        rh.login(username=u, password=p, mfa_code=code, store_session=True)
    else:
        rh.login(username=u, password=p, store_session=True)

def get_equity_cash():
    prof = rh.profiles.load_portfolio_profile()
    equity = float(prof.get("equity") or 0)
    acc = rh.profiles.load_account_profile()
    cash = float(acc.get("cash") or acc.get("portfolio_cash") or 0)
    return equity, cash

def last_price(symbol:str)->float:
    px=rh.stocks.get_latest_price(symbol)[0]; return float(px)

# ----- Stocks -----
def buy_stock_dollars(symbol:str, dollars:float):
    _login()
    order = rh.orders.order_buy_fractional_by_price(symbol, round(float(dollars),2), timeInForce="gfd", extendedHours=False)
    return order

def sell_stock_dollars(symbol:str, dollars:float):
    _login()
    order = rh.orders.order_sell_fractional_by_price(symbol, round(float(dollars),2), timeInForce="gfd", extendedHours=False)
    return order

def stop_loss_market_stock(symbol:str, quantity:int, stop_price:float):
    _login()
    return rh.orders.order_sell_stop_loss(symbol, quantity, round(float(stop_price),2), timeInForce="gfd", extendedHours=False)

# ----- Options (basic: limit only) -----
def buy_option_limit(symbol:str, expiration:str, strike:float, option_type:str, quantity:int, limit_price:float):
    _login()
    return rh.orders.order_buy_option_limit(positionEffect="open", credit_or_debit="debit",
        symbol=symbol, quantity=quantity, expirationDate=expiration, strike=round(float(strike),2),
        optionType=option_type.lower(), price=round(float(limit_price),2), timeInForce="gfd")

def sell_option_limit(symbol:str, expiration:str, strike:float, option_type:str, quantity:int, limit_price:float):
    _login()
    return rh.orders.order_sell_option_limit(positionEffect="close", credit_or_debit="credit",
        symbol=symbol, quantity=quantity, expirationDate=expiration, strike=round(float(strike),2),
        optionType=option_type.lower(), price=round(float(limit_price),2), timeInForce="gfd")

def get_option_instrument_id(symbol: str, expiration: str, strike: float, option_type: str):
    _login()
    try:
        res = r_opts.find_options_by_expiration_and_strike(
            symbol=symbol, expirationDate=expiration,
            strike=str(round(float(strike), 2)), optionType=option_type.lower()
        )
        if res:
            return res[0].get("id")
    except Exception:
        pass
    return None

def get_option_mark(symbol: str, expiration: str, strike: float, option_type: str) -> float | None:
    _login()
    oid = get_option_instrument_id(symbol, expiration, strike, option_type)
    if not oid:
        return None
    try:
        md = r_opts.get_option_market_data(oid)
        if not md:
            return None
        m = md[0]
        # prefer mark_price; fallback to (bid+ask)/2; else last_trade_price
        mark = m.get("mark_price")
        if mark is not None:
            return float(mark)
        bid = m.get("bid_price"); ask = m.get("ask_price")
        if bid is not None and ask is not None:
            return (float(bid) + float(ask)) / 2.0
        last = m.get("last_trade_price")
        return float(last) if last is not None else None
    except Exception:
        return None
