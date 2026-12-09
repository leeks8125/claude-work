# CLAUDE.md

Guidance for Claude Code when working in this repository, on any of the owner's PCs. Each project folder may have its own `CLAUDE.md` with project-specific details; read it before editing that project.

## About the owner
- Korean speaker and a beginner at coding ("vibe coding"). Reply in Korean, explain in plain words, and give concrete steps.
- GitHub account: `leeks8125`. All Claude-made projects live in this one repo (`claude-work`), one folder per project. The local path is `C:\Users\Claude\Project\claude-work\<project>`. New projects go in a new folder here, not in a new repo.
- After every change, commit and push to `main` without being asked. The owner expects GitHub to always hold the latest version.
- Be honest about what can't work (e.g. lottery "prediction"). Never claim a strategy improves lottery odds.

## Projects and live URLs
GitHub Pages serves this repo from `main` (root), so every folder is reachable at `https://leeks8125.github.io/claude-work/<folder>/`.

| Folder | What | Live URL | Open when the owner says |
|---|---|---|---|
| `lunch-picker/` | Nearby lunch 맛집 ranking (Google ratings + Kakao map) | https://leeks8125.github.io/claude-work/lunch-picker/ | "맛집 열어줘", "점심 페이지 열어줘" |
| `lotto-analysis/` | Lotto number generator + backtest + statistics | https://leeks8125.github.io/claude-work/lotto-analysis/ | "로또 열어줘" |
| `pension-picker/` | 연금복권720+ number picker, win checker, statistics | https://leeks8125.github.io/claude-work/pension-picker/ | "연금복권 열어줘" |

The landing page `index.html` at the root links to all of them. Add a card there when a new project folder is created.

### Python projects (run on the PC, not on Pages)
| Folder | What | How to run | Open when the owner says |
|---|---|---|---|
| `stock-sim/` | 주식 모의투자 for 미장 (US, $10,000) and 국장 (KR, ₩10,000,000): manual trading, 🤖 auto-trading bot, 🧪 backtest (Streamlit + yfinance) | double-click `run.bat`, or `python -m streamlit run app.py` → http://localhost:8501 | "모의투자 열어줘", "주식 열어줘", "국장 열어줘" |

- Manual trades are saved per PC in `stock-sim/data/portfolio.json`, which is gitignored. Never commit it.
- The 🤖 auto-trading bot runs on GitHub Actions (`.github/workflows/stock-bot.yml`) and commits its records to `stock-sim/bot-data/` (public, on purpose: virtual money). Status page: `stock-bot/index.html` → https://leeks8125.github.io/claude-work/stock-bot/
  - "자동매매 기준 바꿔줘" → edit `bot.RULES` in `stock-sim/bot.py`, run `--backtest`, push. "자동매매 멈춰줘" → `gh workflow disable stock-bot.yml` (resume: `enable`). "봇 계좌 초기화해줘" → reset `bot-data/` files to `bot.new_state()` and push.
  - Before editing `bot-data/` locally, `git pull` first: the bot pushes there every ~10 minutes during sessions.
- To check a change, test it with `streamlit.testing.v1.AppTest` (buy, sell, oversell, bad ticker). For a screenshot, use Playwright with `channel="msedge"`, because headless Edge `--screenshot` captures a blank page before Streamlit renders.

The old per-project repos (`leeks8125/lunch-picker`, `lotto-analysis`, `pension-picker`) and their local folders were deleted on 2026-12-09, so the old URLs (`leeks8125.github.io/<project>/`) now return 404. Only use the claude-work URLs above.

## Workflow
1. Edit the files. For inline scripts, run a syntax check: extract the `<script>` block and run `node --check`.
2. Commit from the repo root with a short Korean message, then `git push`.
3. Pages rebuilds within 1–2 minutes. Check with `gh api repos/leeks8125/claude-work/pages/builds/latest --jq .status` until it reports `built`.
4. Open the live URL with a cache-busting query (`?v=<random>`).
5. The repo is tagged with the GitHub topic `claude-work`. Keep that topic.

## When the owner says "설치해줘" on a new PC (stock-sim setup)
Run the whole setup without asking for each step. Then report in Korean what was done.
1. **Tools**: check `git --version` and `python --version` (3.10+).
   - If either is missing, install it with winget: `winget install --id Git.Git -e` / `winget install --id Python.Python.3.13 -e`.
   - Reopen the shell, or add the install path to PATH.
   - Git 2.52 crashed on the original PC, so upgrade any 2.52.x with `winget upgrade --id Git.Git`.
2. **Code**:
   - If `C:\Users\Claude\Project\claude-work` exists, run `git pull` there.
   - Otherwise run `git clone https://github.com/leeks8125/claude-work C:\Users\Claude\Project\claude-work`.
   - If `C:\Users\Claude` can't be created, ask the owner where to put it.
3. **Git identity**: if `git config --global user.name` is empty, set the name to `leeks8125`. Ask the owner for the email; don't guess it.
4. **GitHub login, needed to push**:
   - Install the GitHub CLI if missing: `winget install --id GitHub.cli -e`.
   - Ask the owner to run `gh auth login` themselves (browser login), then run `gh auth setup-git`.
5. **Packages**:
   - `python -m pip install --user -r stock-sim/requirements.txt`
   - Dev tools: `python -m pip install --user playwright`. Playwright uses the installed Edge through `channel="msedge"`, so no browser download is needed.
6. **Auto-trading bot**: nothing to install. It runs on **GitHub Actions** (`.github/workflows/stock-bot.yml`), not on any PC.
   - If an old Windows task exists (`Get-ScheduledTask StockSimBot`), remove it with `powershell -ExecutionPolicy Bypass -File stock-sim/setup_bot_task.ps1 -Remove` so the bot doesn't run in two places.
   - Status page for any PC or phone: https://leeks8125.github.io/claude-work/stock-bot/
7. **Verify**:
   - Run the AppTest check from `stock-sim/CLAUDE.md`: buy, sell, oversell, bad ticker. Back up and restore any `data/portfolio.json`.
   - Start the app in the background: `python -m streamlit run app.py --server.headless true --server.address localhost` from `stock-sim/`.
   - Confirm http://localhost:8501 responds, then open it in the browser.
8. Tell the owner:
   - Trades (`data/portfolio.json`) are separate on each PC.
   - Next time they can double-click `stock-sim\run.bat` or say "모의투자 열어줘".
   - Next steps on the roadmap are in `stock-sim/CLAUDE.md`.

## When the owner says "최신으로 받아서 적용해줘" (update a PC that already has stock-sim)
1. In `C:\Users\Claude\Project\claude-work`, run `git pull`.
2. Run `python -m pip install --user -r stock-sim/requirements.txt`.
3. The bot now runs on GitHub Actions. If this PC still has the old `StockSimBot` scheduled task, remove it with `stock-sim/setup_bot_task.ps1 -Remove`.
4. Restart the app if it is running: stop the old Streamlit process first, then confirm http://localhost:8501 responds.
5. Report what changed, using `git log --oneline` since the previous HEAD.

## Claude Code plugins used here (installed per PC, not stored in the repo)
Install these on a new PC so Claude has the same tools. The VS Code chat panel has no `/plugin` command ("isn't available in this environment"), so run the commands in a terminal:
```
claude plugin marketplace add anthropics/claude-plugins-official
claude plugin install frontend-design@claude-plugins-official      # page/UI design (used for stock-bot page and the stock-sim app theme)
claude plugin marketplace add himself65/finance-skills              # third-party, MIT
claude plugin install finance-market-analysis@finance-skills         # yfinance stock/ETF/earnings/correlation/SEPA skills
```
- Plugins installed on claude.ai (e.g. superpowers) sync automatically to `~/.claude/plugins/synced/`. Terminal Claude Code loads them; an already-open VS Code conversation may only see them after a reload or a new conversation.
- Reload VS Code (Developer: Reload Window) and start a new conversation after installing.
