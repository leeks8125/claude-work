@echo off
cd /d "%~dp0"
echo 점심 추천기 서버를 시작합니다. 이 창을 닫으면 서버가 꺼집니다.
start "" http://localhost:5500
python -m http.server 5500
