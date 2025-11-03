# Generates a small mock training payload saved to scripts/mock_payload.json
import json, random
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path; import sys
sys.path.append(str(Path(__file__).resolve().parents[1]))


from app.indicators import calculate_all_indicators

# make fake OHLCV
np.random.seed(42)
n = 250
price = 100 + np.cumsum(np.random.randn(n))
high = price + np.random.rand(n) * 1.0
low  = price - np.random.rand(n) * 1.0
openp = price + np.random.randn(n) * 0.2
close = price + np.random.randn(n) * 0.2
vol = np.random.randint(1_000_000, 5_000_000, size=n)

df = pd.DataFrame({
    "open": openp, "high": high, "low": low, "close": close, "volume": vol
}, index=pd.date_range(end=datetime.now(), periods=n, freq="D"))

rows = []
for i in range(100, n, 10):
    win = df.iloc[:i].tail(200)
    ind = calculate_all_indicators(win)
    # random-ish pnl, biased positive when RSI > 50 and MACD bull
    bias = 3 if (ind["momentum"]["rsi"] > 50 and ind["trend"]["macd_bullish"]) else -1
    pnl = round(random.uniform(-4, 8) + bias, 2)
    rows.append({"pnl_percentage": pnl, "indicators_at_entry": ind})

with open("scripts/mock_payload.json", "w") as f:
    json.dump(rows, f, indent=2)

print("Wrote scripts/mock_payload.json — load it into /train in Swagger UI.")
