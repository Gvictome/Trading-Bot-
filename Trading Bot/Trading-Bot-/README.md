# Trading Bot (Windows + VS Code, all open source, local)

This starter gives you:
- **FastAPI** HTTP API with `/train` and `/analyze`
- **Indicator calculation** using **pandas_ta** fallback (no TA‑Lib install needed on Windows)
- **ML pattern learner** (RandomForest with StandardScaler)
- **Dynamic risk manager** and **trade scorer**
- **Backtest** helper (simple, mock-friendly)
- **Scripts** to help you train with mocked data

## 1) Setup (PowerShell on Windows)

```powershell
# 1) Make a venv
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2) Install requirements
pip install -r requirements.txt

# 3) Run the API
uvicorn app.api:app --host 0.0.0.0 --port 8000 --reload
```

Open http://localhost:8000/docs in your browser.

## 2) Train (mock) then analyze

In another PowerShell:
```powershell
# optional: generate and train on mock data
py scripts/mock_train.py
```

Then in Swagger UI:
- **POST** `/train` with the generated payload (saved at `scripts/mock_payload.json`)
- **POST** `/analyze` with a small OHLCV window (payload example button in docs) or use `scripts/mock_analyze.py`

## 3) Optional: Public URL with VS Code Dev Tunnels
- VS Code → View → **Ports** → Forward port **8000** → Set **Public** → Copy the URL.

## Notes
- This project uses `pandas_ta` for indicators by default (Windows-friendly). If you later install TA‑Lib on Windows, the code will auto‑use it.
- Keep your **feature order stable**: we save `models/feature_order.json` so training == inference.
