# CLAUDE.md

Guidance for Claude Code when working in this repository, on any of the owner's PCs.

## About the owner
- Korean speaker and a beginner at coding ("vibe coding"). Reply in Korean, explain in plain words, and give concrete steps.
- GitHub account: `leeks8125`. The owner keeps local projects under `C:\Users\Claude\Project\<project-name>`.
- After every change, commit and push to `main` without being asked. The owner expects GitHub to always hold the latest version.
- When the owner asks to open the page (e.g. "맛집 열어줘", "페이지 열어줘"), open https://leeks8125.github.io/lunch-picker/?v=<random> in the default browser.

## What this is
A single static page (`index.html`, vanilla JS, no build step) that shows ranked lunch restaurants near the user's current location.

- **Location**: browser Geolocation API. It needs https or localhost; `file://` does not work.
- **Restaurant data and ranking**: Google **Places API (New)** `places:searchText` (query "맛집", `includedType: restaurant`), called with `fetch` straight from the browser.
  - Text Search only allows a rectangle `locationRestriction`, so the code searches the bounding box and drops results outside the radius. It fetches up to 3 pages of 20 via `nextPageToken`; each page is 1 request.
  - "평점순" uses a Bayesian-adjusted score: prior 4.0, m = 30. This stops a place with three 5.0 reviews from ranking first.
- **Map display**: Kakao Maps JS SDK. It is used only for the map, circle and markers. Kakao provides no ratings, which is why Google is used for data.
- **Filters**: radius (300m to 3km, saved in localStorage), price per person (buckets based on Google `priceRange.startPrice`, falling back to `priceLevel`; ~2만 / 2~3만 / 3~5만 / 5만~ / no info; by default only "~2만원" and "정보 없음" are on, as the owner asked; fetched in the same request, at no extra cost), category chips, "hide places with fewer than 10 reviews", and "exclude event venues". Event venues are buffets, banquet and wedding halls, and catering, but 한식뷔페 is always kept, as the owner requested.
- **Memos**: per-place "추천 메뉴 / 가격 / 한줄 메모" saved in localStorage key `lunch-memos` (this browser only, keyed by Google place id). There is no menu API at Google, Kakao or Naver, so menus come from the owner's own notes plus a Naver link (query = name + 구/동 from the address).
- **Cache**: results are stored in localStorage per rounded position and radius for 6 hours, to save Google quota.

## Files
- `index.html`: the whole app (markup, styles, script).
- `config.js`: API keys (`KAKAO_JS_KEY`, `GOOGLE_PLACES_KEY`). It is **committed on purpose** because GitHub Pages must serve it. Both keys are restricted by domain.
- `config.example.js`: template for `config.js`.
- `start.bat`: local run, `python -m http.server 5500`, then opens http://localhost:5500.

## External setup (only the owner can change these in the web consoles)
- **Kakao Developers**, app "개발자의품격":
  - JavaScript SDK domains: `http://localhost:5500` and `https://leeks8125.github.io`.
  - The 카카오맵 service is enabled.
- **Google Cloud**, project `lunch-picker`:
  - The API key is restricted to Places API (New).
  - Allowed HTTP referrers: `https://leeks8125.github.io/*` and `http://localhost:5500/*`.
  - **SearchText is capped at 30 requests per day (about 10 searches of 3 pages)**. This keeps usage inside the free monthly tier. SearchNearby is no longer used. Don't add features that multiply API calls (per-place detail calls, auto-refresh and similar) without telling the owner about the cost impact.
- Any new host or port needs a new domain or referrer added in both consoles by the owner. Claude cannot operate these consoles.

## Workflow
1. Edit the files and run a syntax check of the inline script, e.g. extract the `<script>` block and run `node --check`.
2. Commit with a short Korean message, then `git push`.
3. GitHub Pages rebuilds from `main` (root) within 1–2 minutes. Check with `gh api repos/leeks8125/lunch-picker/pages/builds/latest --jq .status` until it reports `built`.
4. Open the live URL with a cache-busting query string.

## Error meanings shown on the page
- Google 403: the key's referrer or API restriction doesn't match the current host.
- Google 429: the daily quota was used up. It resets the next day and causes no charge.
- Kakao "domain mismatched": the current host isn't registered in the Kakao console.
