# stock-sim (주식 모의투자: 미장 + 국장)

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
  2. ② Strategy backtest tab (done 2026-12-08). See the Backtest section below.
  3. ③ 한국투자증권 (KIS Developers) 모의투자 API. Needs an account and app key. Guide the owner through signup step by step, as was done for the Kakao and Google keys in lunch-picker.
- Keep the framing honest: this is practice only, and backtest results don't predict future returns. This is the same stance as `lotto-analysis`.

## Backtest tab (`backtest.py`)
- `app.py` has two tabs: `st.tabs(["💸 모의투자", "🧪 백테스트"])`.
  - The backtest tab is rendered first in code, so the trading tab's `st.stop()` on a bad ticker doesn't hide it.
- Data unit:
  - 1일, for 1/3/5/10 years
  - 1시간, for 1/3/6 months or 1/2 years. Yahoo only serves 1h bars for about 730 days.
  - Prices are cached for 1h.
- Strategies, each giving a desired position of 1 (hold) or 0 (cash) at each bar's close:
  - 이동평균선 교차: short MA > long MA. Defaults 5/20.
  - RSI band: Wilder RSI, buy below `low` and sell above `high`. Defaults 14 and 30/70.
- `simulate()` trades at the close, assumes fractional shares, and charges `fee` × equity on every buy and sell. The default fee is 0.25% each way.
- The results compare three lines:
  - the strategy with fee (blue, solid)
  - the strategy without fee (blue, dashed)
  - buy-and-hold (orange)
  - These colors passed the dataviz validator in light mode.
- The page also shows a price chart with buy ▲ (red) and sell ▼ (blue) markers, a stats table (final $, total %, CAGR, MDD, trade count, fees), and a trade log with win rate.
- A warning appears when fees exceed 10% of the starting cash.
- The owner asked for this mainly to see how much fees hurt 단타 (short-term trading).
  - Example: AAPL over 5y, daily, MA 5/20. 68 trades, $1,842 in fees, $11,295 vs. $20,459 for buy-and-hold.
- Unit checks: holding all the time must equal buy-and-hold, and one round trip = 1.1 × 0.99².

## Auto-trading bot (`bot.py`, `bot_tab.py`), added 2026-12-09
- The owner asked for "내가 기준을 정해주면 니가 하는" trading and left the rules to Claude ("알아서 정해줘").
- The rules live in `bot.RULES`. Live trading and the backtest share `indicators` / `should_buy` / `exit_reason`, so they always match.
  - Tickers: AAPL, MSFT, NVDA, AMZN, GOOGL. Separate virtual account of $10,000, at most $1,800 per buy, whole shares.
  - Buy when price > 50-day MA **and** 5-day RSI < 30 (a dip inside an uptrend). Don't re-buy a ticker sold the same day.
  - Sell on +8% (익절), on −4% (손절), or when price < 50-day MA × 0.97 (추세 이탈). Fee 0.25% each way.
  - The first draft used RSI14 < 40, which traded only 3 times in 5 years. Six variants were compared, and RSI5 < 30 was picked because it trades about monthly and sits in the middle of the results, not at the top, to avoid overfitting.
  - 5-year backtest of the chosen rule: 57 trades, +12% (MDD −9.7%), vs. equal-weight buy-and-hold +124% (MDD −42%). The owner was told this honestly.
- State is kept in `data/bot_portfolio.json` (gitignored), with the same shape as the manual account plus `entry`, `bought`, `이유`, `enabled`, `last_check`, `last_note`. The log is in `data/bot_log.txt`.
- How it runs:
  - Windows Task Scheduler task `StockSimBot` runs `pythonw bot.py --once` every 30 minutes. It runs on battery, with a 10-minute limit.
  - Register it with `setup_bot_task.ps1`, and remove it with `-Remove`. The file must stay UTF-8 **with BOM**, or Windows PowerShell 5.1 garbles the Korean text.
  - `market_open()` treats the market as open if the last SPY 5-minute bar is under 20 minutes old. This handles weekends and holidays.
  - `--force` skips that check, for tests only. `--backtest` prints the 5-year result.
- The 🤖 자동매매 tab shows:
  - the rules and an on/off toggle (`enabled`)
  - the last check time and note
  - the bot account metrics and holdings, with take-profit and stop-loss prices
  - the trade log with reasons
  - the cached 5-year backtest chart (blue = bot, orange = hold)
  - the log tail, and a reset option
- To test it, run the scratch-style checks: rule unit tests, buy/sell accounting, `check_once()` closed and forced, and the disabled state. Back up and restore the real `bot_portfolio.json` and `bot_log.txt` around tests.

## 국장 (Korean market), added 2026-12-09
- The owner asked for "국장도 같은 형식으로", so the same app now covers both markets.
  - A segmented control at the top switches markets: 🗽 미장 / 🏯 국장. Flag emojis render as "US"/"KR" letters on Windows, so they aren't used.
  - All three tabs take a market dict `m` from `markets.py`.
- `markets.py` holds per-market settings: currency, decimals, start cash, `fee_buy`/`fee_sell`, popular tickers, data-file suffix, market-open probe, hours text, and the helpers `money`, `resolve`, `short`, `name_of`, `axis`, `tip`, `col`.
  - Don't put `~` in hours or caption text: Streamlit markdown turns a pair of tildes into strikethrough.
- KR specifics:
  - Start cash ₩10,000,000, whole shares, prices shown with 0 decimals.
  - Costs: broker fee 0.015% on both sides, plus 증권거래세 0.20% on sells (the 2026 rate; ETFs are treated the same for simplicity).
  - Market hours are 09:00–15:30 KST. The open-check probe is KODEX 200 (069500.KS), with a 40-minute lag allowance because Yahoo's KR 5m bars lag about 20 minutes.
  - Tickers are `######.KS` (KOSPI) or `.KQ` (KOSDAQ). `resolve()` accepts a Korean name (from `KR_NAMES`, about 30 popular stocks, partial match allowed) or a 6-digit code.
  - Yahoo returns bogus MUTUALFUND data for the wrong suffix, so a code is valid only if `info.quoteType` is EQUITY or ETF **and** `info.exchange` matches (KS→KSC, KQ→KOE).
- Data files use the suffix `_kr`: `portfolio_kr.json`, `bot_portfolio_kr.json`, `bot_log_kr.txt`. The US files keep their original names.
- Bot:
  - `bot.RULES` is keyed by market. KR tickers are 삼성전자, SK하이닉스, 현대차, NAVER, KB금융, at ₩1,800,000 per trade, with the same indicator rules as US.
  - `python bot.py --once` checks both markets. The same `StockSimBot` task covers both. `--market KR` limits a run to one market.
  - KR 5-year backtest: +13.5% (MDD −4.9%) vs. equal-weight buy-and-hold +287% (MDD −55.8%).
- Data note: Samsung and SK hynix both fell about 30% on 2026-07-31 in Yahoo data. No split is recorded, so this is treated as real.

## Bot schedule change (2026-12-09)
- The owner asked for "실행은 각 장이 시작된 시간으로부터 2시간, 조회는 1분단위". This supersedes the earlier "every 30 min" notes.
- `bot.in_window(mk)` allows trading only on weekdays, from the open until open + `WINDOW_HOURS` (2), in exchange-local time (`markets.tz` / `markets.open`).
  - US: 09:30–11:30 ET, which is 23:30–01:30 KST, or 22:30–00:30 KST during DST.
  - KR: 09:00–11:00 KST.
  - Outside the window the bot neither buys nor sells; held positions wait until the next window.
- `check_once()` per call:
  1. `live_prices()`: one `yf.download` of 1-minute bars for all 5 tickers. It gives the current price and a freshness check, using `probe_lag_min` to catch holidays.
  2. `daily_closes()`: 6 months of daily closes, cached once per day in `data/daily_cache{_kr}.pkl`.
  3. Today's bar is replaced by the live price, or appended if the daily data doesn't have today yet.
  - About 7 seconds per run for both markets.
- `setup_bot_task.ps1` registers 2 weekly (Mon–Fri) triggers, both repeating every 1 minute:
  - 09:00 for 2 hours (KR)
  - 22:30 for 3 hours (US, covering both the DST and standard open)
  - Exec limit 2 minutes, IgnoreNew.
  - Unit test: the window logic was checked with 12 cases covering boundaries, weekends, and DST.
- The backtest still uses daily closes, so it approximates the intraday live rule.

## Bot moved to GitHub Actions (2026-12-09)
- The owner wanted the bot to run with the PC off and to see it from any PC or phone. This supersedes the Task Scheduler notes above; the `StockSimBot` task was removed on the original PC.
- `.github/workflows/stock-bot.yml` (repo root): crons `45 23 * * 0-4` (KR, 08:45 KST) and `15 13` / `15 14 * * 1-5` (US, DST and standard). The wrong US one exits right away (more than `PRE_WAIT_MIN` = 40 min before the open). `workflow_dispatch` takes `market` (KR/US). Concurrency per market, `contents: write`, timeout 200 min.
  - GitHub cron minimum is 5 minutes and runs can start late, so each run is **one job per session** that loops: `python bot.py --loop --market KR --push` waits for the open, then calls `check_once()` every minute until open + 2h, and exits early on a holiday (no fresh data 45 min after the open).
  - `git_push()` commits only `bot-data/`, right after a trade or every 10 minutes, with `pull --rebase` retries. Scheduled workflows get disabled after 60 days without repo activity; the bot's own commits keep it active.
- Records live in `stock-sim/bot-data/bot_portfolio{_kr}.json` and `bot_log{_kr}.txt` (committed, public). `save_state` also writes `rules`, `start_cash`, `take_profit`, `stop_loss`, `market` for the web page. Times are KST; history rows carry `거래일` (exchange date) for the no-re-buy rule.
- `stock-bot/index.html` (repo root, Pages): KR/US tabs, status (green dot when checked within 20 min), totals using `last_prices`, holdings with take-profit/stop-loss, history, rules. Reads `../stock-sim/bot-data/*.json`, falling back to raw.githubusercontent. Refreshes every 60 s. Korean colors: red up, blue down.
- `bot_tab.py` reads the same files from raw.githubusercontent (60 s cache), falling back to the local files. The on/off toggle and reset button were removed: stop with `gh workflow disable stock-bot.yml`, reset by rewriting `bot-data/` and pushing.
- `markets.py` imports altair/streamlit lazily so the runner only needs `yfinance pandas`.
- Phone alerts (2026-12-09): `bot.notify()` posts every buy/sell to ntfy.sh (JSON publish, so Korean titles work). The topic name lives **only** in the repo secret `NTFY_TOPIC` (the repo is public; never commit it). No secret means no alert. Test: run the workflow with `test_notify: true`, or locally `NTFY_TOPIC=... python bot.py --test-notify`.

## Full regular session (2026-12-09)
- The owner asked to check "정규장 시작부터 정규장 종료까지" instead of the first 2 hours. `markets.close` was added (US 16:00 ET, KR 15:30 KST) and `window()` now returns open→close; `WINDOW_HOURS` is gone.
- A GitHub job lasts at most 6 h, and a session is 6.5 h. So `run_loop` stops after `MAX_RUN_MIN` (330) and pushes without writing "오늘 운영 끝"; a second cron (`0 3 * * 1-5` KR = 12:00 KST, `30 17 * * 1-5` US = 12:30/13:30 ET) sits pending in the same concurrency group and takes over until the close. Holidays: the second run exits after its first check (no fresh data, past open + 45 min). Job timeout is 350 min.

## Universe = top 100 by trading value (2026-12-09)
- The owner asked for "종목도 거래상위100건". Each market now trades the **top 100 by 거래대금 (price × volume)** instead of 5 fixed stocks. `RULES[mk]["tickers"]` is only a fallback.
- `fetch_universe(mk)`: `yf.screen` with region + `intradaymarketcap` > `min_cap` (KR ₩100억 (was ₩5천억 until 2026-12-09), US $20억), pools the top 500 by `dayvolume` and top 500 by market cap, keeps `quoteType == EQUITY` (no ETFs), sorts by price × volume. KR names come from `KR_NAMES`, else Naver (`m.stock.naver.com/api/stock/<code>/basic` → `stockName`); US names are tickers.
- `load_universe(mk)` refreshes once per exchange day and saves `bot-data/universe{_kr}.json` (public). `run_loop` calls it **before the open**, so the ranking is the previous day's; a mid-day manual run ranks by partial-day volume.
- `check_once` checks universe ∪ holdings (~5 s per minute for 100 tickers). Held stocks that fall out of the top 100 are still watched until sold. `last_note` is now a summary (checked / uptrend count / holdings / 3 closest to a buy). `state["names"]` maps codes to names for the app and web page.
- `daily_closes` caches per day and downloads only missing tickers.
- `backtest(mk, years, tickers=...)` uses one batch `yf.download`; tickers listed later are skipped until they have data. **Look-ahead bias**: today's top 100 already includes past winners, so results flatter the rule. Results on 2026-12-09:
  - KR: bot +81.8% (MDD −22.5%, 937 trades, 37% win) vs. hold-the-same-100 +401% (MDD −52.6%).
  - US: bot −8.8% (MDD −46%, 603 trades, 37% win) vs. hold +173% (MDD −29.8%). Fees (0.25% each way) and frequent stop-losses eat the edge. The owner was told honestly.

## Half take-profit + 20% sizing (2026-12-09)
- The owner asked: "+4에 반절 익절 +8에 전부익절로 하고 매수금액은 최대 총계좌금액의 20%".
- `RULES`: `half_profit` 0.04, `take_profit` 0.08, `max_weight` 0.20 (the fixed `per_trade` was removed). `exit_decision(price, h, ma, r)` returns `(reason, qty)`: full exit on +8% / −4% / trend break, otherwise `절반 익절` of `qty // 2` once (`h["half_done"]`; skipped when qty is 1). `buy_qty()` caps a buy at 20% of cash + holdings at current prices. `trade()` handles partial sells (proportional cost, realized P/L on the sold part). Live and backtest share these.
- 5-year backtest on the same top-100 lists (look-ahead bias applies), told to the owner honestly:
  - KR: old rule (no half, 18%) +37.6% (MDD −33.1%) → new +12.8% (MDD −32.3%), win rate 36% → 53%.
  - US: old +3.8% (MDD −44.2%) → new −2.6% (MDD −42.4%), win rate 38% → 57%.
  - Variant "after the half sale, stop at break-even": KR −6.1%, US +13.1%. Mixed, so not adopted.
  - Hold the same stocks: KR +401%, US +175%.
- Same day, after seeing the numbers, the owner chose to **turn the half take-profit off again** (`half_profit: None`) and keep 20% sizing. The code path stays for later. At exactly 20% sizing the backtest gave KR −1.0% (MDD −39.8%) and US −13.8% (MDD −43.1%), versus +37.6% / +3.8% at 18%. Such a swing from a 2-point sizing change means the backtest is path-dependent noise (which candidates get cash first); differences between these rule variants are not meaningful. Told to the owner honestly.

## Universe uses today's trading value (2026-12-09)
- The owner asked: "종목은 전날 기준이 아니고 금일기준으로". `load_universe` now refreshes every `UNIVERSE_REFRESH_MIN` (10) minutes during the session (the saved file has `ts`). Yahoo's `regularMarketVolume` is today's cumulative volume once the market is open, so the ranking moves to today's 거래대금 as the day goes on. Right after the open (and in the pre-open call in `run_loop`) it is effectively the previous day's ranking.
- Known names are reused on refresh (no repeated Naver calls). The log notes only new entrants. A refresh takes about 3 s.

## No preferred shares, account reset (2026-12-09)
- The owner reset the KR bot account twice ("매수내역 없애주고 다시 천만원부터"), then asked to drop 우선주. `is_preferred()` treats a KR code not ending in `0` as preferred (005935, 18064K, 005387); `fetch_universe` skips them and fills 100 with the next common stocks.
- How to reset an account: cancel the running Actions run first (otherwise its `pull --rebase` conflicts on the state file), write `bot.new_state(mk)` with `save_state`, clear the log, push, then `gh workflow run stock-bot.yml -f market=KR`. The owner allowed restarting runs for this.

## US universe includes 1x equity ETFs (2026-12-09)
- The owner compared ① stocks only vs. ② stocks + 1x ETFs and chose ②. `RULES["US"]["etfs"]` lists 30 1x equity ETFs (SPY, QQQ, IWM, DIA, VOO, IVV, VTI, RSP, sector SPDRs, SMH, SOXX, XBI, KRE, ARKK, EEM, EFA, FXI, KWEB, EWJ, EWZ). No leveraged or inverse ETFs: they hit the −4% stop constantly, decay, and inverse ones fight the uptrend rule.
- The screener can't list ETFs, so `fetch_universe` adds them from a 5-day daily `yf.download` (last bar price × volume) and ranks them with the stocks; about 17–19 make the top 100.
- 5-year backtest: ① −13.8% (MDD −43.1%) vs. ② +15.1% (MDD −39.2%); but stocks + all 30 ETFs gave −19.1% and ETFs alone +3.2% (MDD −23%), so the gap is mostly path noise. S&P 500 hold +55%. Told honestly.
- KR still excludes ETFs.

## Ideas not done yet (only if the owner asks)
- Top 1,000 universe (owner asked 2026-12-09, then chose to watch 100 for a few weeks first). If done: two-stage checks (holdings + near-buy candidates every minute, full rescan every 10 min), because 1,000 tickers take about 50 s per 1-minute download and risk Yahoo rate limits; KR would need `min_cap` near ₩1,000억 (only about 500 KR stocks are above ₩5천억). Backtest 100 vs. 1,000 first.
- **Next step the owner chose: 한국투자증권 (KIS) 모의투자 API**, then a small real account later (the owner first wants to watch the current Yahoo version). They asked about 삼성증권: no personal Open API was found; 키움, 토스, KB, LS have REST APIs, but KIS is recommended (모의투자 server, most docs). Planned design (verify limits in the official docs when connecting):
  - KIS REST quotes are one call per ticker, about 2/s on 모의 and 20/s on 실전; the websocket holds about 40 real-time registrations.
  - So use the **websocket for held stocks** (instant take-profit/stop-loss) and **REST scans for the 100 candidates** (모의 about 1 min, 실전 10–20 s).
  - Before real money, add: a daily buy cap, duplicate-order protection, an emergency stop, private records (not the public `bot-data/`), and failure alerts.
  - The owner asked about 30-second polling on Yahoo; it was advised against (1-minute bars, 15–20 min delay, rate-limit risk).
- A chart of total assets over time, built from history or daily snapshots.
- Fractional shares, or limit orders.
- A watchlist.
- Korean-style up/down colors (red up, blue down) for metrics.

## Setting up on another PC
1. `git clone https://github.com/leeks8125/claude-work` (or `git pull` if it is already cloned).
2. Install Python 3.10+, then double-click `stock-sim/run.bat`. It installs `streamlit` and `yfinance` automatically.
3. Before changing code, test with `streamlit.testing.v1.AppTest`: buy, sell, oversell, and a bad ticker. For screenshots, use Playwright (`pip install playwright`, `channel="msedge"`); a headless Edge `--screenshot` captures a blank page.

### Take profit 8% → 12% (2026-12-09)
- Owner asked about higher take-profit after seeing the bot lag buy-and-hold. KR backtest on the ₩100억 universe (look-ahead biased): 5y TP8 +94% (MDD −20%, win 37%) / TP12 +131% (−23%, 31%) / TP15 +184% / TP20 +226% (−28%, 26%); 3y TP8 +126% / TP12 +169% / TP15 +167% / TP20 +180%. Higher TP was better in both periods (consistent, unlike the cap change), but win rate drops and MDD grows. Owner chose **12%** (`take_profit` 0.12, shared by KR and US).
- Same day the KR `min_cap` went ₩5천억 → ₩100억 (5y +24% vs +96%, same win rate; likely noise from ~21 swapped names). Owner is watching both for a few weeks.

### One-month report (2026-12-09)
- Owner: "run it for a month from tomorrow and tell me the result". `bot.py --report` (REPORT_FROM = 2026-12-10) sums both accounts (value, return, buys/sells, win rate, realized P/L, holdings) plus the same-period KOSPI (^KS11) / S&P500 (^GSPC) change, writes `bot-data/report.json`, and sends it by ntfy.
- `.github/workflows/stock-bot-report.yml` runs it on 2027-01-10 10:00 KST (cron `0 1 10 1 *`, would repeat every Jan 10 — delete the file after). Can also be run by hand (workflow_dispatch).

### App redesign (2026-12-09)
- Same design family as the stock-bot web page ("bank counter + passbook"): `.streamlit/config.toml` sets the light/dark theme (grey-blue background, IBM Plex Sans KR / IBM Plex Mono, red primary = 매수). `ui.py` injects CSS (metric deltas recolored Korean-style: up red, down blue; 매도 button blue via the `st-key-sell_*` class) and `ui.passbook()` draws trade history as a passbook (date · memo · ±amount · running balance from start_cash, newest on top). Used for the manual history (app.py) and the bot history (bot_tab.py). Chart colors: line #1f5fc0, buy #cf2e2e, sell #1f5fc0.
- Restart the app after changing `config.toml` (theme is read at startup).

### Backup schedule runs (2026-12-10)
- On 2026-12-09 GitHub never fired the US crons (13:15 / 14:15 / 17:30 UTC), and the KR 23:45 cron had not fired by 00:17 UTC (09:17 KST); one stray run at 16:00 UTC came in as KR and skipped. KR was started by hand (workflow_dispatch) at 09:18 KST on 12-10.
- Fix: hourly backup crons during each session (KR `5 0-6 * * 1-5`, US `35 13-20 * * 1-5`) replace the old single handoff crons (`0 3`, `30 17`). Concurrency per market keeps one running + one pending, so backups wait, then take over after the 330-minute handoff, or exit at once when the session is over. No duplicate trading.

### Relay ("이어달리기") runs (2026-12-14)
- The hourly backup crons did not help: GitHub delivered schedule events hours late or at random times (e.g. a KR cron at 14:33 UTC, US crons at 05:04 / 06:31 UTC), so they exited at once. From 12-10 to 12-12 the US bot never traded and KR missed most sessions. 한진칼 was bought 12-09 and, with the bot offline, was only sold on 12-11 14:30 KST at −9.4% (stop is −4%). The owner restarted KR by hand on 12-11.
- Fix: `bot.py --loop --chain` + a final workflow step that always dispatches the next run of the same market (`gh workflow run`, `actions: write`, GITHUB_TOKEN may trigger workflow_dispatch). Outside the session, the run sleeps until 2 min before the next weekday open, in chunks of at most `MAX_RUN_MIN` (330 min). In session it trades until the close or the 330-minute limit, then hands off. Each run lasts at least 10 min, so a crash loop is at most ~6 runs/hour. Concurrency keeps one running + one pending per market, so the chain cannot multiply. The crons `45 23 * * 0-4` (KR) and `15 13 * * 1-5` (US) stay only to restart a broken chain.
- To stop the bot: `gh workflow disable stock-bot.yml`. Cancelling a run is not enough, because the dispatch step runs with `if: always()`.

### KR account reset again (2026-12-14 12:04 KST)
- Owner: "금액 초기화 후 오늘부터 다시 시작". Cancelled both KR runs (the old-style run and its pending relay run), reset `bot_portfolio_kr.json` to ₩10,000,000 with no holdings (this dropped the 한진칼 10주 bought at 11:59), pushed, then dispatched a new KR relay run. The US account was left alone: it had never traded, and its relay run was already waiting for the open, so touching its file would conflict.
- One-month report moved to REPORT_FROM 2026-12-14, cron 2027-01-14 10:00 KST.

### Comparison accounts: ₩1,000,000 and ₩100,000,000 (2026-12-14)
- Owner asked to run the same bot with ₩100만 and compare. `ACCOUNTS = {"KR": {"": None, "_1m": 1_000_000}, "US": {"": None}}`: every check loads each account (`bot_portfolio_kr_1m.json`), computes prices and indicators once, and runs `decide()` per account. Trades in the extra account are logged and notified with a "[100만원 계좌]" tag. Each state now keeps `equity` (date → total, for the chart) and `skipped` (buy signals that could not afford even 1 share, once per stock per day, last 50). `rules_text`, `new_state`, `load_state`, `save_state`, `state_file`, and `trade` take `acct=""`. `report()` lists every account.
- Page: `stock-bot/compare.html` shows a side-by-side table, a daily return chart (purple #6b4fb8 / teal #0f8f78; dark #9a82ea / #2fae96; validated with the dataviz palette checker), the "couldn't afford" list, and recent trades. Linked from the stock-bot footer and the root index.
- Why they differ: at 20% per buy, the ₩100만 account can spend about ₩20만 per stock, so stocks priced above that (SK하이닉스, 효성중공업 …) are skipped.
- Same day: added a ₩1억 account (`_100m`, "1억 계좌"). The page now compares three accounts: amber #b0651a/#d0873c (1억), purple (1000만), teal (100만), all-pairs CVD check passed. Table labels were shortened for 390px.
- 12-14: cancelling a run that was less than 10 minutes old broke the chain, because the minimum-duration sleep outlasted the cancel grace period. Now a cancelled job dispatches immediately (`job.status == cancelled`). Restarted KR by hand.
- Same day: the US also got comparison accounts `_1k` ($1,000) and `_100k` ($100,000) beside the $10,000 main one, a 10x step like KR. Their state files were pre-created so the page shows them before the first US session. compare.html now has 국장/미장 tabs (`?m=US`), market-specific currency, and explanation text.

## Stall alert + close summary (2026-12-14)
- **Stall watch** (`watch_others`, `idle_until` in bot.py): while a relay run waits outside its own session, it checks the *other* market every 5 min (KR and US sessions never overlap, so each watches the other). It reads the other bot's state from `origin/main` (`git fetch` + `git show`). If that market is in session (≥20 min after open) and `last_check` is ≥25 min old (`STALL_MIN`), it sends an ntfy "⚠️ … 봇 멈춤" alert and restarts it: cancels the stuck in-progress run (its last step dispatches the next one) or dispatches a new run if none. At most one alert per market per hour. Skipped when the note says 휴장/오늘 운영 끝.
- Needs `GH_TOKEN` in the bot step env and `run-name: 주식 자동매매 봇 (KR|US)` so runs are identifiable by market.
- Limitation: if both bots die at once nobody watches — the backup crons are the last resort.
- **Close summary** (`close_summary`): at the normal end of a session (not handoff), one ntfy message per market with every account's total, return since start, today's change (vs previous `equity` day), today's trade count, holdings. On a holiday it sends nothing (changed 2026-12-25, see the end of this file).

## 단타 (scalp) account — 1-minute bars (2026-12-16)
- Extra account `_scalp` per market (KR ₩10,000,000 → `bot_portfolio_kr_scalp.json`, US $10,000 → `bot_portfolio_scalp.json`), runs in the same relay run and reuses the 1m bars `live_prices` already downloads (`check_once` routes `_scalp` to `scalp_decide`, others to the swing `decide`).
- Rules (`SCALP` in bot.py): buy when 1m RSI(14) crosses up through 30 and price ≥ today's VWAP; entries only from open+5min to close−30min (by last bar time); ≤20% per buy; max 2 buys per stock per day. Sell +4% / −2% (changed from +2%/−1% on 2026-12-16 at the owner's request, after the backtest), everything at close−10min; anything left from a previous day is sold immediately.
- No per-trade ntfy for scalp (too many); it appears in the close summary as "단타 …".
- **KR Yahoo 1m bars arrive ~20 min late** → KR scalp trades on delayed prices. Real-time needs the KIS API.
- Status page: second tab group 기본/단타 (`?m=KR&s=scalp`). The compare page does not include scalp (it compares start amounts).
- Tests: `python test_scalp.py` (no network, 14 tests). Backtest: `python bot.py --scalp-backtest --market KR` (~75s per market, last 7 days of 1m bars; fills at that minute's close, today's universe → optimistic).
- Backtest 2026-12-07..16 (7 trading days), 2%/1%: KR +0.17% (183 sells, win 44%, fees ₩553k ≈ 5.5% of capital), US −9.22% (104 sells, win 22%, fees $685). Variants (info only, not adopted): KR 1.5/1 −0.6%, 3/1.5 +4.3%, 4/2 +11.4%; US 1.5/1 −10.1%, 3/1.5 −7.5%, 4/2 −5.6%. Fees dominate; US fees are 0.25%/side.
- US 1-month scalp backtest (2026-11-18..12-15, 19 trading days, 1m bars downloaded in 7-day chunks): +4%/−2% → −12.75% (177 sells, win 27%, fees $1,240 ≈ 12.4% of capital; 129 of 177 exits were the close−10min flat); +2%/−1% → −18.22% (260 sells, win 25%, fees $1,645). SPY over the same span −6.28%. Before fees the strategy was roughly flat — US fees (0.25%/side) are what sink it.
- Same US month with fees 0.07%/side (event-rate what-if, not adopted): +4%/−2% → −4.35% (fees $362), +2%/−1% → −7.04%.
- KR 1-month scalp backtest (2026-11-18..12-16, 21 trading days): +4%/−2% → **+11.68%** (308 sells, win 46%, fees ₩890k); +2%/−1% → −10.03% (480 sells, fees ₩1.45M). KOSPI same span −0.33%. Caveats: today's universe (look-ahead), fills at the minute close, and live KR runs on ~20-min-late Yahoo bars, so live results should be worse.
- +6%/−3% what-if (same month data, not adopted): KR +20.70% (221 sells, win 51%, 16/21 plus days, 160 exits at close−10min); US −6.82% at 0.25% fees, +1.35% at 0.07% fees (149 sells, 126 at close−10min). Wider exits keep scoring better — partly because most trades just become "hold until close"; beware fitting one month.
- **Two scalp accounts (2026-12-16):** `SCALP_ACCTS = {"_scalp": +4%/−2%, "_scalp6": +6%/−3%}` — same signal and start cash, only the exits differ. Files `bot_portfolio{_kr}_scalp.json` / `bot_portfolio{_kr}_scalp6.json`. Page tabs 기본 / 단타 4% / 단타 6% (`?s=scalp` / `?s=scalp6`). Close summary rows "단타 +4/-2% …" and "단타 +6/-3% …".
- **Scalp accounts per start amount (2026-12-16):** every swing amount also gets both scalp rules — KR `_scalp{,_1m,_100m}` / `_scalp6{,_1m,_100m}` (₩1000만/100만/1억), US `_scalp{,_1k,_100k}` / `_scalp6{,_1k,_100k}` ($10,000/$1,000/$100,000). Built in a loop right after `ACCOUNTS`; `is_scalp(a) = a.startswith("_scalp")`; `SCALP_ACCTS[a]` gives the rule. 9 accounts per market now. Scalp accounts also record `skipped` (1 share too expensive). compare.html has a 기본/단타 4%/단타 6% selector (`?s=scalp|scalp6`); file = `bot_portfolio{_kr}{_scalp|_scalp6}{amount suffix}.json`.
- **US universe 100 → 200 (2026-12-16):** `RULES["US"]["top_n"] = 200`; KR also → 200 the same day (rank 200 ≈ ₩150억 daily value, ~10 of 200 lack 50 days of data). Lowering the US cap floor ($20억 → $3억) was tested first and changed nothing (top dollar-volume names are all large caps), so the owner chose more names instead. One `check_once("US")` takes ~10–14 s with 200 names.
- **US cap floor $20억 → $1억 (2026-12-16, owner's request).** Off-hours check showed no small caps entering the top 200 (only ranking noise among large caps); small caps can enter on days they trade heavily.
- **1-month comparison with the new universe (200 names, US cap $1억), 2026-12-16:** default amounts (₩1000만 / $10,000), 1m data from 11-18.
  - KR: 기본 +0.02% (daily, from 11-20, 6 sells), 단타4% +2.63% (331 sells, win 47%), 단타6% **+19.25%** (238 sells, win 52%, 15/21 plus days); KOSPI −0.55%.
  - US: 기본 +2.62% (from 11-20, 1 sell), 단타4% −16.38% (213 sells, fees $1,261), 단타6% −13.30% (169 sells); SPY −4.49%.
  - vs the 100-name universe: KR 단타4% dropped (+11.68 → +2.63), 단타6% held (+20.70 → +19.25); US scalps got worse (−12.75 → −16.38, −6.82 → −13.30).
- **US cap floor back to $20억 (2026-12-16, same day)** after the 200-name backtest showed US scalps worse with the $1억 floor. US top_n stays 200.
- US 1-month at $20억 / 200 names (rerun after the revert): 기본 +2.62%, 단타4% −15.94% (220 sells, fees $1,255), 단타6% −12.95% (170 sells, fees $1,062). Practically the same as $1억 — the cap floor barely matters; the 200-name universe (vs 100) is what made US scalps worse (−12.75 / −6.82 with 100 names).

## Holiday handling, sizing change (2026-12-25)
- **Position sizing: 20% of total equity → 20% of available cash (owner's request).** One buy may now spend at most `max_weight` (20%) of the account's current cash, not of cash + holdings. Implemented as `spend_limit(cash, r)` and `buy_qty(price, cash, fee_buy, r)` (the `total` argument was removed); live, scalp and backtest share them, and the skipped-buy record uses `spend_limit` too.
  - Effect: each next buy is smaller (20%, 16%, 12.8%, …), so cash never runs out and the account keeps a reserve. The first buy of an account is the same size as before.
  - Small accounts: a stock costing more than 20% of the remaining cash cannot be bought (₩100만 account: ₩20만 at first, less after each buy), so more "skipped" records appear.
  - 5-year backtest (daily, today's top-200 list so it is optimistic; buy-and-hold was +281% KR / +125% US), old sizing → new sizing at RSI 30: KR +99.9% (MDD −34.8%) → +58.4% (−28.8%); US +45.4% (−36.0%) → +20.4% (−30.5%). Lower drawdown, lower return, as expected. Treat differences as noise (see the 12-09 note above).
- **Holiday handling in `run_loop`:** a day with no live price at all is a holiday (`open_seen_day` / `holiday_day` in the base account's state). On a holiday: no notification, the run ends, and `next_session` skips that day, so the chain sleeps until the next trading day. Before this, a holiday ended the run, the next run restarted the same day, and the close summary was sent about every 10 min (26 times on 12-25 KR). The close summary is also sent only once per day (`summary_day`), which covers early-close days such as 12-24 US. A short mid-session data gap is not a holiday (`open_seen_day` already set), so the old retry behaviour stays.
- **RSI 30 / 25 / 20 backtest (5 years, old sizing):** KR +99.9 / +7.5 / +15.5%, US +45.4 / +22.4 / +37.7%. The results zig-zag (25 was worst) and buy-and-hold beat all of them (survivorship-biased), so the owner kept 30.
