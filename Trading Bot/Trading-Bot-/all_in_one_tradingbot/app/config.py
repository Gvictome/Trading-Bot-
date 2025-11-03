import os, json, threading
from typing import Any, Dict
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

CONFIG_PATH = Path("data/config.json")
CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

DEFAULT = {
    "safe_mode": os.getenv("SAFE_MODE", "true").lower() == "true",
    "webhook_token": os.getenv("WEBHOOK_TOKEN", ""),
    "account_balance": float(os.getenv("ACCOUNT_BALANCE", "5000")),
    "max_dollars_per_trade": 25.0,
    "min_dollars_per_trade": 10.0,
    "use_fractional": True,
    "auto_trade_on_webhook": False,       # stocks analyzer
    # --- NEW (options automation) ---
    "auto_place_options": False,          # TV alert places options order immediately
    "auto_options_exit": False,           # background monitor auto-closes at TP/SL
    "poll_seconds": 15,                   # mark-price poll period in seconds
    "indicator_settings": {"use_rsi": True, "use_macd": True, "use_adx": True, "use_bbands": True, "use_mfi": True}
}


_lock = threading.Lock()

def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            try:
                cfg = json.load(f)
                return {**DEFAULT, **cfg}
            except Exception:
                return DEFAULT.copy()
    return DEFAULT.copy()

def save_config(cfg: Dict[str, Any]):
    with _lock:
        with CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
