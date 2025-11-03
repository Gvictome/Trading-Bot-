# -*- coding: utf-8 -*-
import os, json, requests
import streamlit as st

API = os.getenv("BOT_API", "http://localhost:8000")
st.set_page_config(page_title="All-in-One Trading Bot", layout="wide")

# -------- Header --------
colL, colR = st.columns([3, 1])
with colL:
    st.title("All-in-One Trading Bot")
with colR:
    try:
        h = requests.get(f"{API}/health", timeout=5).json()
        safe_mode = h.get("safe_mode", True)
        status = "**Backend:** ✅  \n**SAFE MODE:** " + ("🟢 ON" if safe_mode else "🔴 OFF")
        st.markdown(status)
    except Exception:
        st.error(f"Backend not reachable at {API}. Start it first.")
        st.stop()

# -------- Tabs --------
tab1, tab2, tab3, tab4 = st.tabs(["📈 Chart & Options", "🧠 Train", "⚙️ Settings", "📝 Orders (manual)"])

# ===================== Tab 1: Chart & Options (Primary) =====================
with tab1:
    with st.sidebar:
        st.subheader("Symbol / Timeframe")
        symbol = st.text_input("Symbol", value="AAPL", key="analyze_symbol")
        timeframe = st.selectbox("Timeframe", ["1H", "4H", "D"], index=0, key="analyze_tf")

    st.subheader("TradingView Chart")
    tv_height = 560
    interval_map = {"1H": "60", "4H": "240", "D": "D"}
    iv = interval_map.get(timeframe, "60")

    tv_html = f'''
    <div class="tradingview-widget-container">
      <div id="tradingview_widget"></div>
      <script type="text/javascript" src="https://s3.tradingview.com/tv.js"></script>
      <script type="text/javascript">
      new TradingView.widget({{
          "width": "100%",
          "height": "{tv_height}",
          "symbol": "{symbol}",
          "interval": "{iv}",
          "timezone": "Etc/UTC",
          "theme": "dark",
          "style": "1",
          "locale": "en",
          "toolbar_bg": "#111827",
          "enable_publishing": false,
          "allow_symbol_change": true,
          "hide_side_toolbar": false,
          "container_id": "tradingview_widget"
      }});
      </script>
    </div>
    '''
    st.components.v1.html(tv_html, height=tv_height + 20, scrolling=True)

    st.markdown("---")
    st.subheader("Trade from TradingView alert (Options)")
    st.write("Use the Pine script provided to send **symbol, expiration, strike, type, qty, TP, SL** via webhook.")

    with st.expander("Webhook URL & Example"):
        cfg = requests.get(f"{API}/config", timeout=10).json()
        wh = cfg.get("webhook_token", "")
        webhook = f"https://qnrtsx57-8000.use2.devtunnels.ms/webhooks/tradingview_options?token=supersecretstring"
        st.code(webhook, language="text")
        st.caption("In TradingView: set this as the webhook URL in your alert.")

# ===================== Tab 2: Train =====================
with tab2:
    st.subheader("Train your model")
    if st.button("Run mock training", key="btn_mock_train"):
        try:
            r = requests.post(f"{API}/train/mock", timeout=120).json()
            st.success(r)
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.markdown("**Upload CSV** with `pnl_percentage` and `indicators_at_entry` (JSON).")
    file = st.file_uploader("Upload CSV", type=["csv"], key="train_csv")
    if file is not None:
        try:
            import pandas as pd
            df = pd.read_csv(file)
            if "pnl_percentage" in df.columns and "indicators_at_entry" in df.columns:
                df["indicators_at_entry"] = df["indicators_at_entry"].apply(json.loads)
                rows = df.to_dict(orient="records")
                r = requests.post(f"{API}/train", json=rows, timeout=300).json()
                st.success(r)
            else:
                st.error("CSV missing required columns.")
        except Exception as e:
            st.error(f"Failed to parse/train: {e}")

# ===================== Tab 3: Settings =====================
with tab3:
    st.subheader("Bot Settings")
    try:
        cfg = requests.get(f"{API}/config", timeout=10).json()
    except Exception as e:
        st.error(str(e))
        cfg = {}

    c1, c2, c3 = st.columns(3)
    with c1:
        safe_mode_new = st.toggle("SAFE MODE", value=cfg.get("safe_mode", True), key="cfg_safe")
        auto_trade = st.toggle("Auto-trade on webhook (stocks)", value=cfg.get("auto_trade_on_webhook", False), key="cfg_auto_webhook")
        auto_place_options = st.toggle("Auto place (options) on webhook", value=cfg.get("auto_place_options", False), key="cfg_auto_place")
        auto_options_exit = st.toggle("Auto close options at TP/SL", value=cfg.get("auto_options_exit", False), key="cfg_auto_exit")
    with c2:
        min_d = st.number_input("Min $ per stock trade", value=float(cfg.get("min_dollars_per_trade", 10.0)), min_value=1.0, step=1.0, key="cfg_min_d")
        max_d = st.number_input("Max $ per stock trade", value=float(cfg.get("max_dollars_per_trade", 25.0)), min_value=1.0, step=1.0, key="cfg_max_d")
        poll = st.number_input("Poll seconds (options monitor)", value=float(cfg.get("poll_seconds", 15)), min_value=2.0, step=1.0, key="cfg_poll")
    with c3:
        acct = st.number_input("Fallback account balance ($)", value=float(cfg.get("account_balance", 5000.0)), min_value=0.0, step=100.0, key="cfg_acct")
        wh = st.text_input("Webhook token", value=cfg.get("webhook_token", ""), key="cfg_wh")

    if st.button("Save settings", key="cfg_save"):
        try:
            new_cfg = dict(
                cfg,
                safe_mode=safe_mode_new,
                auto_trade_on_webhook=auto_trade,
                auto_place_options=auto_place_options,
                auto_options_exit=auto_options_exit,
                poll_seconds=float(poll),
                min_dollars_per_trade=min_d,
                max_dollars_per_trade=max_d,
                account_balance=acct,
                webhook_token=wh,
            )
            r = requests.post(f"{API}/config", json=new_cfg, timeout=10).json()
            st.success("Saved. Refresh the page to reload header status.")
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.subheader("TradingView Webhook URL (options)")
    st.code(f"https://qnrtsx57-8000.use2.devtunnels.ms/webhooks/tradingview_options?token=supersecretstring", language="text")

# ===================== Tab 4: Orders (manual) =====================
with tab4:
    st.subheader("Options – Manual Limit Orders")
    c1, c2, c3, c4, c5 = st.columns(5)
    osym = c1.text_input("Underlying", value="AAPL", key="opt_underlying")
    oexp = c2.text_input("Expiration (YYYY-MM-DD)", value="2025-12-19", key="opt_exp")
    ostrike = c3.number_input("Strike", value=200.0, step=0.5, key="opt_strike")
    otype = c4.selectbox("Type", ["call", "put"], key="opt_type")
    oqty = c5.number_input("Quantity (contracts)", min_value=1, value=1, step=1, key="opt_qty")
    c6, c7 = st.columns(2)
    olimit = c6.number_input("Limit price ($/contract)", min_value=0.01, value=0.25, step=0.01, format="%.2f", key="opt_limit")

    if c6.button("Buy Option (respects SAFE MODE)", key="btn_opt_buy"):
        try:
            r = requests.post(
                f"{API}/options/buy",
                json={
                    "symbol": osym,
                    "expiration": oexp,
                    "strike": float(ostrike),
                    "option_type": otype,
                    "quantity": int(oqty),
                    "limit_price": float(olimit),
                },
                timeout=30
            ).json()
            st.write(r)
        except Exception as e:
            st.error(str(e))

    if c7.button("Sell Option (respects SAFE MODE)", key="btn_opt_sell"):
        try:
            r = requests.post(
                f"{API}/options/sell",
                json={
                    "symbol": osym,
                    "expiration": oexp,
                    "strike": float(ostrike),
                    "option_type": otype,
                    "quantity": int(oqty),
                    "limit_price": float(olimit),
                },
                timeout=30
            ).json()
            st.write(r)
        except Exception as e:
            st.error(str(e))
    st.markdown("---")
    st.subheader("Auto-Exit Watchlist (TP/SL)")
    try:
        wl = requests.get(f"{API}/automation/watchlist", timeout=10).json()
        witems = wl.get("items", [])
    except Exception as e:
        st.error(str(e))
        witems = []

    if not witems:
        st.caption("No auto-exit watches. When an auto webhook with TP/SL is received, items appear here.")
    else:
        for w in witems:
            with st.container(border=True):
                cA, cB, cC = st.columns([3,3,2])
                cA.markdown(f"**{w['symbol']} {w['otype'].upper()} {w['strike']} exp {w['expiration']}**")
                cB.caption(f"Qty: {w['qty']} | TP: {w.get('tp','-')} | SL: {w.get('sl','-')} | Created: {w.get('created_at','')}")
                if cC.button("Cancel Watch", key=f"cancel_watch_{w['id']}"):
                    r = requests.post(f"{API}/automation/watchlist/cancel", json={"id": w["id"]}).json()
                    st.write(r)
                    st.rerun()


st.caption("Options-focused UI. Stocks tools kept minimal and disabled by SAFE MODE unless you turn them on.")
