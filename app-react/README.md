# MarketTrace React dashboard

Independent React + Vite UI for the existing Python investigation API. The legacy dashboard remains unchanged.

Start the Python server from the repository root:

```sh
python -m app.server
```

Then, in this directory:

```sh
npm ci
npm run dev
```

Open http://127.0.0.1:5173/react/ . The development server proxies absolute `/api/*` requests to the Python server on port 8080.

Production build and local preview:

```sh
npm run build
npm run preview
```

Open http://127.0.0.1:4173/react/ . The static output is in `dist/`; assets use the `/react/` base path. After building, the Python server serves the static React build directly at http://127.0.0.1:8080/react/ while preserving the legacy dashboard at /. The Python API must be same-origin or reverse-proxied from the static host if deployed separately. No cloud deployment is implied.

The dashboard provides branch selection, quality and quote metrics (withheld if invalid), filtered delivery timeline, incident payload/decision inspector, prior valid snapshot, typed dependency path, local volatility result, and a filterable clean/damaged/repaired comparison. Source badges are derived from the API: no live market feed, live Snowflake connection, or durable revision storage is represented; the separately verified Snowflake demo is documented in docs/snowflake-evidence. The React UI parses broad numeric values as strings when necessary so nanosecond timestamps are not rounded by JavaScript. Async requests are canceled and stale responses discarded when selections change. Errors are shown with retry controls.

Keyboard-accessible native controls and responsive CSS; horizontal scrolling is available for the comparison table.

## Browser smoke test

With the Python API and Vite dev server running, install Chromium once using `npx playwright install chromium` (or set `PLAYWRIGHT_CHROMIUM_PATH=/path/to/chromium` for an existing installation), then run `npm run test:browser`. Optional `MARKETTRACE_REACT_URL` overrides the dev URL, for instance to test the static preview. The smoke test exercises the real dashboard and API.
