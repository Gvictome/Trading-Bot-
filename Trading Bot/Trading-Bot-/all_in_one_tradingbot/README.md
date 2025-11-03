# All-in-One Trading Bot (Windows + VS Code + No-Code UI)

This bundle gives you a **single local host** with:
- **Streamlit UI** (no-code) for training, indicator settings, TradingView chart, and Robinhood trading (stocks & basic options).
- **FastAPI** backend with ML/risk engine, TradingView webhook, Robinhood order helpers, and config storage.
- **Launcher** script to start both services and open the UI.

## 0) Prereqs
- **Python 3.12 (x64)** on Windows
- **VS Code** (Terminal works fine)

## 1) Setup
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a `.env` file in the project root:
```
WEBHOOK_TOKEN=supersecretstring
SAFE_MODE=true
ACCOUNT_BALANCE=5000
RH_USERNAME=your_email@example.com
RH_PASSWORD=your_password
RH_TOTP=BASE32AUTHAPPSECRET    # recommended; otherwise you'll get SMS prompts
```

## 2) Launch
```powershell
# Terminal A (backend):
uvicorn app.api:app --host 0.0.0.0 --port 8000 --reload

# Terminal B (UI):
streamlit run ui/streamlit_app.py --server.port 8501
```

Open **http://localhost:8501**

## 3) TradingView Webhook
- Expose your API port 8000 with VS Code **Dev Tunnels** (View → Ports → Forward 8000 → Public).
- In TradingView Alert → **Webhook URL**:
  `https://<your-tunnel>.devtunnels.ms/webhooks/tradingview?token=supersecretstring`
- Alert message (JSON):
```json
{
  "symbol": "{{ticker}}",
  "timeframe": "{{interval}}",
  "bars": [{
    "t": "{{time}}",
    "o": {{open}},
    "h": {{high}},
    "l": {{low}},
    "c": {{close}},
    "v": {{volume}}
  }]
}
```

## 4) Notes
- Keep **SAFE_MODE=true** until you trust it. The UI shows status in the header.
- Options are supported via **limit** orders only. Stops/TP for options are simulated by placing limit sells when thresholds are met.
- Educational software. Use small sizes and verify broker terms.
