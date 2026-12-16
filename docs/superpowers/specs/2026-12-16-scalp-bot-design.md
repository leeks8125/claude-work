# 단타(1분봉) 봇 — design (2026-12-16)

## Intent
The owner wants to see whether intraday trading makes money faster than the current swing bot
(holds days, daily 50MA + RSI5). Run a separate day-trading account next to the swing bot and compare.

## Decided with the owner
- Separate accounts, swing bot untouched: KR ₩10,000,000, US $10,000.
- 1-minute bars (Yahoo has no 30s bars; real 30s/tick needs the KIS API — later, if this works).
- Proposed rules (approved): buy when 1m RSI drops low then turns up; max 20% of account per stock;
  +2% take-profit, −1% stop-loss; sell everything 10 min before close (nothing overnight);
  max 2 buys per stock per day; backtest on recent 1m data first; "단타" view on the status page;
  close-summary notification includes the scalp account.

## Approaches considered
1. **Extra account inside the existing relay run (picked)** — `check_once` already downloads 1m bars for
   the top-100 universe every minute; reuse them. No extra workflow, no extra data calls.
2. Separate workflow/relay for scalping — doubles Actions runs and Yahoo calls, more relay failure points.
3. Replace the swing bot — loses the comparison baseline (owner chose "separate").

## Builder's calls (mine)
- Signal: RSI(14) on 1m closes crosses up through 30 (prev < 30, now ≥ 30) AND price ≥ today's VWAP.
- Entries only between open+5min and close−30min (by bar time). Liquidation at wall clock ≥ close−10min.
- Account key `_scalp` → `bot_portfolio{_kr}_scalp.json`; uses the same `trade()` / fees / history format.
- KR Yahoo 1m bars arrive ~20 min late: the sim trades on delayed prices. Documented, not fixable without KIS.
- Fees are big relative to ±1–2% moves (US 0.25%/side, KR ~0.23% round trip) — backtest reports net of fees.
- Backtest: last ~7 days of 1m bars (Yahoo limit), same minute-by-minute rules, shared cash.
