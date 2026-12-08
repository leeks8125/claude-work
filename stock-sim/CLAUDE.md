# stock-sim (미국주식 모의투자)

Read the root `../CLAUDE.md` first; it covers the owner, the workflow, and the commit/push rule. This file holds the project context so work can continue on any PC.

## What it is
- A Python app (Streamlit + yfinance) that runs locally rather than on GitHub Pages. Start it with `run.bat`, which opens http://localhost:8501 and binds to localhost only.
- Virtual cash: START_CASH = $10,000.
- Prices: Yahoo Finance via yfinance, delayed about 15 minutes. Cached 60s for quotes, 300s for charts, 600s for the USD/KRW rate.
- Fee: 0.25% (`FEE_RATE`) on both buy and sell. Whole shares only.
- Average cost includes the buy fee. Realized P/L on a sale = proceeds after fee − avg cost × qty.
- Saved state: `data/portfolio.json`, with keys `cash`, `holdings{sym:{qty,cost}}`, `history[]`, `created`.
  - The file is gitignored, so each PC keeps its own account.
  - Don't commit it unless the owner explicitly asks to sync trades.
- UI is in Korean. The price chart is an Altair single-series line (2px, hover tooltip and rule, no legend).
- Popular-ticker buttons are laid out 5 per row.
- Auto-refresh was added on 2026-12-08 at the owner's request. A segmented control offers 30초 / 1분 / 끄기, with 30초 as the default.
  - Three `st.fragment(run_every=...)` blocks rerun on that timer: the summary metrics (with a "마지막 업데이트" time), the selected stock's price metric, and the holdings table.
  - `evaluate()` reloads `portfolio.json` from disk, so the fragments show the latest trades.
  - `quote()` is cached for only 15s.
  - The price chart and the trade form are not inside fragments.
- Before running AppTest, back up any real `data/portfolio.json`, because the test writes to it.

## History and decisions
- 2026-12-08: the owner chose step ① "직접 만드는 모의투자" with US stocks (미장).
- The roadmap offered to the owner, in order:
  1. ① This app (done).
  2. ② Strategy backtest tab, e.g. moving-average crossover vs. buy-and-hold on historical data.
  3. ③ 한국투자증권 (KIS Developers) 모의투자 API. Needs an account and app key. Guide the owner through signup step by step, as was done for the Kakao and Google keys in lunch-picker.
- Keep the framing honest: this is practice only, and backtest results don't predict future returns. This is the same stance as `lotto-analysis`.

## Ideas not done yet (only if the owner asks)
- A chart of total assets over time, built from history or daily snapshots.
- Fractional shares, or limit orders.
- A watchlist.
- Korean-style up/down colors (red up, blue down) for metrics.

## Setting up on another PC
1. `git clone https://github.com/leeks8125/claude-work` (or `git pull` if it is already cloned).
2. Install Python 3.10+, then double-click `stock-sim/run.bat`. It installs `streamlit` and `yfinance` automatically.
3. Before changing code, test with `streamlit.testing.v1.AppTest`: buy, sell, oversell, and a bad ticker. For screenshots, use Playwright (`pip install playwright`, `channel="msedge"`); a headless Edge `--screenshot` captures a blank page.
