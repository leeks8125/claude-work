# CLAUDE.md

이 저장소에서 작업하는 Claude Code를 위한 안내입니다. 집 PC나 회사 PC 어디서 작업하든 똑같이 적용됩니다. 프로젝트 폴더마다 `CLAUDE.md`가 따로 있을 수 있으니, 그 프로젝트를 고치기 전에 먼저 읽어 주세요.

## 주인 정보
- 한국어를 쓰고, 코딩은 처음 해보는 사람입니다("바이브 코딩" 입문자).
  - **답변과 문서는 모두 한글로 작성**합니다.
  - 쉬운 말로 설명하고, 해야 할 일은 단계별로 알려 주세요.
- GitHub 계정은 `leeks8125`입니다.
  - Claude가 만든 프로젝트는 전부 이 저장소(`claude-work`) 하나에 폴더별로 들어 있습니다.
  - 로컬 경로는 `C:\Users\Claude\Project\claude-work\<프로젝트>`입니다.
  - 새 프로젝트는 새 저장소를 만들지 말고 여기에 새 폴더로 만듭니다.
- 무언가 바꿀 때마다 따로 말하지 않아도 커밋하고 `main`에 push합니다. GitHub에 항상 최신 버전이 있어야 합니다.
- 안 되는 것은 솔직하게 말해 주세요(예: 복권 번호 "예측"). 어떤 전략이 당첨 확률을 높인다고 말하지 않습니다.

## 프로젝트와 웹주소
GitHub Pages가 이 저장소의 `main` 브랜치 루트를 보여 줍니다. 그래서 모든 폴더는 `https://leeks8125.github.io/claude-work/<폴더>/`로 열립니다.

| 폴더 | 내용 | 웹주소 | 이렇게 말하면 열기 |
|---|---|---|---|
| `lunch-picker/` | 내 주변 점심 맛집 순위 (구글 평점 + 카카오 지도) | https://leeks8125.github.io/claude-work/lunch-picker/ | "맛집 열어줘", "점심 페이지 열어줘" |
| `lotto-analysis/` | 로또 번호 생성 + 백테스트 + 통계 | https://leeks8125.github.io/claude-work/lotto-analysis/ | "로또 열어줘" |
| `pension-picker/` | 연금복권720+ 번호 뽑기, 당첨 확인, 통계 | https://leeks8125.github.io/claude-work/pension-picker/ | "연금복권 열어줘" |

루트의 `index.html`이 시작 페이지이고, 모든 프로젝트로 가는 링크가 있습니다. 새 프로젝트 폴더를 만들면 여기에 카드를 하나 추가해 주세요.

### 파이썬 프로젝트 (웹이 아니라 PC에서 실행)
| 폴더 | 내용 | 실행 방법 | 이렇게 말하면 열기 |
|---|---|---|---|
| `stock-sim/` | 미국주식 모의투자: 가상 $10,000로 야후 파이낸스의 실제 주가를 사고팖 (Streamlit + yfinance) | `run.bat` 더블클릭 또는 `python -m streamlit run app.py` → http://localhost:8501 | "모의투자 열어줘", "주식 열어줘" |

- 거래 기록은 PC마다 `stock-sim/data/portfolio.json`에 따로 저장됩니다.
  - 이 파일은 gitignore에 들어 있습니다. 주인이 요청하지 않으면 커밋하지 마세요.
- 고친 뒤에는 `streamlit.testing.v1.AppTest`로 매수, 매도, 보유 수량보다 많이 팔기, 없는 종목을 테스트해 주세요.
- 화면 캡처는 Playwright(`channel="msedge"`)로 합니다. 헤드리스 Edge `--screenshot`은 Streamlit 화면이 그려지기 전에 찍혀서 빈 화면이 나옵니다.

예전 개별 저장소(`leeks8125/lunch-picker`, `lotto-analysis`, `pension-picker`)에는 위 주소로 옮겨 주는 페이지만 남아 있습니다. 그 저장소들에서는 작업하지 마세요.

## 작업 순서
1. 파일을 고칩니다. HTML 안의 스크립트는 `<script>` 부분을 따로 꺼내 `node --check`로 문법을 검사합니다.
2. 저장소 루트에서 짧은 한글 메시지로 커밋하고 `git push` 합니다.
3. Pages는 1~2분 안에 다시 만들어집니다. `gh api repos/leeks8125/claude-work/pages/builds/latest --jq .status`가 `built`가 될 때까지 확인합니다.
4. 캐시를 피하도록 `?v=<임의의 숫자>`를 붙여 웹주소를 엽니다.
5. 이 저장소에는 GitHub 토픽 `claude-work`가 붙어 있습니다. 이 토픽은 그대로 유지합니다.
