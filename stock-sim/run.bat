@echo off
cd /d "%~dp0"
python -m pip install --user -q streamlit yfinance
python -m streamlit run app.py
