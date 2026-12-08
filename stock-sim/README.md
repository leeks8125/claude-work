# 📈 미국주식 모의투자 (stock-sim)

가상의 **$10,000**로 실제 미국 주가(Yahoo Finance, 약 15분 지연)를 사고팔아 보는 연습용 프로그램입니다.

## 실행 방법 (PC에서 실행)
1. 파이썬 설치 (https://www.python.org)
2. 이 폴더의 **`run.bat` 더블클릭** → 브라우저가 자동으로 열립니다 (http://localhost:8501)
   - 직접 실행: `pip install -r requirements.txt` 후 `python -m streamlit run app.py`

## 기능
- 인기 종목 버튼(AAPL, NVDA, TSLA, SPY…) 또는 티커 입력으로 종목 보기 + 가격 그래프(1개월~5년)
- 매수/매도 (수수료 0.25%), 보유 종목 평가손익·수익률, 거래 내역, 원화 환산 총자산
- 처음부터 다시 시작(초기화)

거래 기록은 `data/portfolio.json`에 PC마다 따로 저장되며 GitHub에는 올라가지 않습니다.

> 연습·공부용입니다. 모의투자 수익이 실제 투자 수익을 보장하지 않습니다.
