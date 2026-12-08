# CLAUDE.md

Project-specific guidance for the `lunch-picker/` folder. Owner preferences and the commit/deploy workflow are in the root `CLAUDE.md`.

- Live URL: https://leeks8125.github.io/claude-work/lunch-picker/. When the owner says "맛집 열어줘" or "점심 페이지 열어줘", open it with `?v=<random>`.
- Moved from the standalone `lunch-picker` repo into `claude-work` on 2026-12-08. The page origin is still `https://leeks8125.github.io`, so the Kakao/Google domain settings below didn't need to change. Browser localStorage (radius, cache) carries over too.

## What this is
A single static page (`index.html`, vanilla JS, no build step) that shows ranked lunch restaurants near the user's current location.

- **Location**: browser Geolocation API. It needs https or localhost; `file://` does not work.
- **Restaurant data and ranking**: Google **Places API (New)** `places:searchText` (query "맛집", `includedType: restaurant`), called with `fetch` straight from the browser.
  - Text Search only allows a rectangle `locationRestriction`, so the code searches the bounding box and drops results outside the radius. It fetches up to 3 pages of 20 via `nextPageToken`; each page is 1 request.
  - "평점순" uses a Bayesian-adjusted score: prior 4.0, m = 30. This stops a place with three 5.0 reviews from ranking first.
- **Map display**: Kakao Maps JS SDK. It is used only for the map, circle and markers. Kakao provides no ratings, which is why Google is used for data.
- **Filters**: radius (300m to 3km, saved in localStorage), price per person (buckets based on Google `priceRange.startPrice`, falling back to `priceLevel`; ~2만 / 2~3만 / 3~5만 / 5만~ / no info; by default only "~2만원" and "정보 없음" are on, as the owner asked; fetched in the same request, at no extra cost), category chips, "hide places with fewer than 10 reviews", and "exclude event venues". Event venues are buffets, banquet and wedding halls, and catering, but 한식뷔페 is always kept, as the owner requested.
- **Menus**: no menu API exists at Google, Kakao or Naver. The "메뉴·리뷰 (네이버)" link searches Naver with name + 구/동 from the address. A per-place memo feature was tried and removed at the owner's request; do not re-add it unless asked.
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

## Error meanings shown on the page
- Google 403: the key's referrer or API restriction doesn't match the current host.
- Google 429: the daily quota was used up. It resets the next day and causes no charge.
- Kakao "domain mismatched": the current host isn't registered in the Kakao console.
