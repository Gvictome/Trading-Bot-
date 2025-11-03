# Sends a quick analyze payload to the API for testing (requires requests)
import requests, json, numpy as np
from datetime import datetime, timedelta
from pathlib import Path; import sys
sys.path.append(str(Path(__file__).resolve().parents[1]))


url = "http://localhost:8000/analyze"

n = 220
price = 100 + np.cumsum(np.random.randn(n))
high = price + np.random.rand(n) * 1.0
low  = price - np.random.rand(n) * 1.0
openp = price + np.random.randn(n) * 0.2
close = price + np.random.randn(n) * 0.2
vol = np.random.randint(1_000_000, 5_000_000, size=n)

bars = []
now = datetime.utcnow()
for i in range(n):
    bars.append({
        "t": (now - timedelta(minutes=n - i)).isoformat()+"Z",
        "o": float(openp[i]), "h": float(high[i]), "l": float(low[i]), "c": float(close[i]), "v": float(vol[i])
    })

payload = {"symbol": "AAPL", "timeframe": "1H", "bars": bars}
r = requests.post(url, json=payload, timeout=30)
print(r.status_code)
print(json.dumps(r.json(), indent=2))
