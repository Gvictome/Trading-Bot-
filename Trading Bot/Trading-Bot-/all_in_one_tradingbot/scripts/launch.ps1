Start-Process powershell -ArgumentList "uvicorn app.api:app --host 0.0.0.0 --port 8000 --reload"
Start-Process powershell -ArgumentList "streamlit run ui/streamlit_app.py --server.port 8501"
