# app/indicators.py
import numpy as np
import pandas as pd

# Try TA-Lib; if not, use the pure-Python 'ta' classes (Windows-friendly)
try:
    import talib
    USE_TALIB = True
except Exception:
    USE_TALIB = False
    from ta.momentum import RSIIndicator, StochasticOscillator, WilliamsRIndicator
    from ta.trend import CCIIndicator, MACD, ADXIndicator
    from ta.volume import MFIIndicator, OnBalanceVolumeIndicator, AccDistIndexIndicator
    from ta.volatility import BollingerBands, AverageTrueRange

def _last(x, n=1, default=np.nan):
    try:
        return x.iloc[-n]
    except Exception:
        return default

def _nz(x, default=0.0):
    try:
        if x is None:
            return default
        if isinstance(x, float) and (np.isnan(x) or np.isinf(x)):
            return default
        return float(x)
    except Exception:
        return default

def calculate_all_indicators(df: pd.DataFrame):
    # required columns
    for col in ["open", "high", "low", "close", "volume"]:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")

    close = df["close"]; high = df["high"]; low = df["low"]; vol = df["volume"]
    ind = {}

    # -------- Price Action --------
    if USE_TALIB:
        sma20 = talib.SMA(close, 20); sma50 = talib.SMA(close, 50); sma200 = talib.SMA(close, 200)
        ema9 = talib.EMA(close, 9); ema21 = talib.EMA(close, 21)
    else:
        sma20 = close.rolling(20).mean(); sma50 = close.rolling(50).mean(); sma200 = close.rolling(200).mean()
        ema9 = close.ewm(span=9, adjust=False).mean(); ema21 = close.ewm(span=21, adjust=False).mean()

    ind["price_action"] = {
        "sma_20": _nz(_last(sma20)),
        "sma_50": _nz(_last(sma50)),
        "sma_200": _nz(_last(sma200)),
        "ema_9": _nz(_last(ema9)),
        "ema_21": _nz(_last(ema21)),
        "price_above_sma20": 1 if _nz(_last(close)) > _nz(_last(sma20)) else 0,
        "price_above_sma50": 1 if _nz(_last(close)) > _nz(_last(sma50)) else 0,
        "price_above_sma200": 1 if _nz(_last(close)) > _nz(_last(sma200)) else 0,
    }

    # -------- Momentum --------
    if USE_TALIB:
        rsi = talib.RSI(close, 14)
        slowk, slowd = talib.STOCH(high, low, close)
        cci = talib.CCI(high, low, close, 20)
        mfi = talib.MFI(high, low, close, vol, 14)
        will = talib.WILLR(high, low, close, 14)
    else:
        rsi = RSIIndicator(close=close, window=14).rsi()
        stoch = StochasticOscillator(high=high, low=low, close=close, window=14, smooth_window=3)
        slowk = stoch.stoch()
        slowd = stoch.stoch_signal()
        cci = CCIIndicator(high=high, low=low, close=close, window=20).cci()
        mfi = MFIIndicator(high=high, low=low, close=close, volume=vol, window=14).money_flow_index()
        will = WilliamsRIndicator(high=high, low=low, close=close, lbp=14).williams_r()

    ind["momentum"] = {
        "rsi": _nz(_last(rsi)),
        "rsi_oversold": 1 if _nz(_last(rsi)) < 30 else 0,
        "rsi_overbought": 1 if _nz(_last(rsi)) > 70 else 0,
        "stoch_k": _nz(_last(slowk)),
        "stoch_d": _nz(_last(slowd)),
        "cci": _nz(_last(cci)),
        "mfi": _nz(_last(mfi)),
        "williams_r": _nz(_last(will)),
    }

    # -------- Trend --------
    if USE_TALIB:
        macd, macds, macdh = talib.MACD(close)
        adx = talib.ADX(high, low, close, 14)
        plus_di = talib.PLUS_DI(high, low, close, 14)
        minus_di = talib.MINUS_DI(high, low, close, 14)
    else:
        macd_obj = MACD(close=close, window_slow=26, window_fast=12, window_sign=9)
        macd = macd_obj.macd()
        macds = macd_obj.macd_signal()
        macdh = macd_obj.macd_diff()

        adx_obj = ADXIndicator(high=high, low=low, close=close, window=14)
        adx = adx_obj.adx()
        plus_di = adx_obj.adx_pos()
        minus_di = adx_obj.adx_neg()

    macd_bull = int(_nz(_last(macd)) > _nz(_last(macds)))
    macd_cross_up = 0
    if pd.notna(_last(macd)) and pd.notna(_last(macds)) and pd.notna(_last(macd, 2)) and pd.notna(_last(macds, 2)):
        macd_cross_up = int((_last(macd) > _last(macds)) and (_last(macd, 2) <= _last(macds, 2)))

    ind["trend"] = {
        "macd": _nz(_last(macd)),
        "macd_signal": _nz(_last(macds)),
        "macd_histogram": _nz(_last(macdh)),
        "macd_bullish": macd_bull,
        "macd_cross_up": macd_cross_up,
        "adx": _nz(_last(adx)),
        "adx_strong": 1 if _nz(_last(adx)) > 25 else 0,
        "plus_di": _nz(_last(plus_di)),
        "minus_di": _nz(_last(minus_di)),
        "di_bullish": 1 if _nz(_last(plus_di)) > _nz(_last(minus_di)) else 0,
    }

    # -------- Volatility --------
    if USE_TALIB:
        upper, mid, lower = talib.BBANDS(close, timeperiod=20)
        atr = talib.ATR(high, low, close, 14)
    else:
        bb = BollingerBands(close=close, window=20, window_dev=2)
        mid = bb.bollinger_mavg()
        upper = bb.bollinger_hband()
        lower = bb.bollinger_lband()
        atr = AverageTrueRange(high=high, low=low, close=close, window=14).average_true_range()

    bbw = 0.0
    if _nz(_last(mid)) != 0:
        bbw = (_nz(_last(upper)) - _nz(_last(lower))) / _nz(_last(mid))

    denom = (_nz(_last(upper)) - _nz(_last(lower)))
    bbpos = 0.5 if denom == 0 else (_nz(_last(close)) - _nz(_last(lower))) / denom

    atr_val = _nz(_last(atr))
    atr_pct = (atr_val / max(_nz(_last(close)), 1e-8)) * 100.0

    ind["volatility"] = {
        "bb_upper": _nz(_last(upper)),
        "bb_middle": _nz(_last(mid)),
        "bb_lower": _nz(_last(lower)),
        "bb_width": bbw,
        "bb_position": bbpos,
        "atr": atr_val,
        "atr_percent": atr_pct,
        "volatility_high": 1 if (atr_val / max(_nz(_last(close)), 1e-8)) > 0.02 else 0,
    }

    # -------- Volume --------
    vol_sma = vol.rolling(20).mean()
    vol_ratio = _nz(_last(vol)) / max(_nz(_last(vol_sma)), 1e-8)

    if USE_TALIB:
        obv = talib.OBV(close, vol)
        ad = talib.AD(high, low, close, vol)
        adosc = talib.ADOSC(high, low, close, vol)
    else:
        obv = OnBalanceVolumeIndicator(close=close, volume=vol).on_balance_volume()
        ad = AccDistIndexIndicator(high=high, low=low, close=close, volume=vol).acc_dist_index()
        # Chaikin Oscillator approximation: short EMA - long EMA of AD line
        adosc = ad.ewm(span=3, adjust=False).mean() - ad.ewm(span=10, adjust=False).mean()

    obv_slope = 0.0
    if isinstance(obv, pd.Series) and len(obv) > 5:
        obv_slope = (_nz(_last(obv)) - _nz(_last(obv, 5))) / 5.0

    ind["volume"] = {
        "volume": _nz(_last(vol)),
        "volume_sma": _nz(_last(vol_sma)),
        "volume_ratio": vol_ratio,
        "obv": _nz(_last(obv)),
        "obv_slope": obv_slope,
        "ad": _nz(_last(ad)),
        "adosc": _nz(_last(adosc)),
        "volume_spike": 1 if _nz(_last(vol)) > 1.5 * _nz(_last(vol_sma)) else 0,
    }

    # -------- Patterns (zeros for now) --------
    ind["patterns"] = {
        "cdl_doji": 0, "cdl_hammer": 0, "cdl_engulfing": 0, "cdl_morningstar": 0, "cdl_three_soldiers": 0
    }

    # -------- Market Structure --------
    piv = (_nz(_last(high)) + _nz(_last(low)) + _nz(_last(close))) / 3.0
    rng = _nz(_last(high)) - _nz(_last(low))
    close_pos = 0.5 if rng == 0 else (_nz(_last(close)) - _nz(_last(low))) / rng

    ind["structure"] = {
        "pivot": piv,
        "r1": 2 * piv - _nz(_last(low)),
        "r2": piv + (_nz(_last(high)) - _nz(_last(low))),
        "s1": 2 * piv - _nz(_last(high)),
        "s2": piv - (_nz(_last(high)) - _nz(_last(low))),
        "daily_range": rng,
        "close_position": close_pos,
    }

    # sanitize NaNs
    for cat in ind:
        for k, v in ind[cat].items():
            if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))):
                ind[cat][k] = 0.0

    return ind

