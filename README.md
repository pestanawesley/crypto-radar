# Crypto Radar

A lightweight, dependency‑free crypto market radar. Pure Python standard library on the
backend, a single self‑contained web panel on the front end. It pulls **live** market data
straight from the Crypto.com public REST API and turns it into a plain‑language read of each
asset — no paid libraries, no build step, no database.

> Personal research tool. It does **not** place orders and is **not** investment advice — it
> shows the data and a reasoning, the decision is always the user's.

## What it does

- **Live radar** — a scrollable board of assets updating from real Crypto.com REST quotes.
- **Click an asset → full read**, split into three plain-language panels:
  - **Swing** (multi‑day horizon)
  - **Day trade** (intraday horizon)
  - **Verdict** — a consolidated 🟢/🟡/🔴 call that also weighs **volume**, not just price.
- Stablecoins are filtered out of the radar; gold is kept as a reference asset.

## Design choices

- **Zero third‑party dependencies** — only the Python standard library (`http.server`,
  `urllib`, `json`). Runs anywhere Python 3.11 runs, offline‑friendly, trivial to audit.
- **Real data only** — every number comes from a live REST call; nothing is estimated or
  mocked. (Gotcha handled: Crypto.com REST returns instrument names with an underscore, so the
  symbol is split with `rsplit`.)
- **Single file** — the whole app is `app.py` (server + embedded panel).

## Run it

```bash
python app.py          # serves the panel on http://127.0.0.1:5077
```

Python 3.11+, no `pip install` required.

## Stack

Python 3.11 (standard library only) · Crypto.com public REST API · single‑file HTTP server + embedded HTML/JS panel.
