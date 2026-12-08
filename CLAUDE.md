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
| `stock-sim/` | 미국주식 모의투자: virtual $10,000, real Yahoo Finance prices (Streamlit + yfinance) | double-click `run.bat`, or `python -m streamlit run app.py` → http://localhost:8501 | "모의투자 열어줘", "주식 열어줘" |

- Trades are saved per PC in `stock-sim/data/portfolio.json`, which is gitignored. Never commit it.
- To check a change, test it with `streamlit.testing.v1.AppTest` (buy, sell, oversell, bad ticker). For a screenshot, use Playwright with `channel="msedge"`, because headless Edge `--screenshot` captures a blank page before Streamlit renders.

The old per-project repos (`leeks8125/lunch-picker`, `lotto-analysis`, `pension-picker`) now only hold a redirect page pointing to the URLs above. Don't develop in them.

## Workflow
1. Edit the files. For inline scripts, run a syntax check: extract the `<script>` block and run `node --check`.
2. Commit from the repo root with a short Korean message, then `git push`.
3. Pages rebuilds within 1–2 minutes. Check with `gh api repos/leeks8125/claude-work/pages/builds/latest --jq .status` until it reports `built`.
4. Open the live URL with a cache-busting query (`?v=<random>`).
5. The repo is tagged with the GitHub topic `claude-work`. Keep that topic.
