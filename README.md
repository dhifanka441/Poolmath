# PoolMath — should you actually LP this Solana pool?

> **Contest:** Built for the [Long Tail Hackathon](https://superteam.fun/earn/hackathon/long-tail) — CoinGecko API × Superteam Earn · **Trading & Financial Markets** track.

PoolMath is an **LP reality-check** for Solana pools. Give it a pool
(or let it pick from CoinGecko's trending/new Solana lists) and it
backtests a hypothetical position — **$10,000 by default, split 50/50
by value** between the pool's two tokens — over every window the
keyless data can observe (**1h, 6h, 24h**):

- **Impermanent loss** — constant-product IL from the pair's price
  ratio over the window
- **Estimated fee income** — the pool's real volume × your share of
  the pool, under three *labelled* fee scenarios
- **vs simply holding** — the same two tokens, untouched

…with the **risk side first-class**: an IL table across windows,
thin-liquidity and pool-age flags, position-size warnings, and an
explicit "what this does NOT model" box on every report. Every
number is real fetched data or arithmetic on it — PoolMath never
fabricates a figure, and a window whose inputs are missing is
reported as *insufficient data*, not estimated.

Sample output (live run, 2026-12-03): the top trending Solana pool,
**Warren / BRK.Bx** on Raydium (reserve $111,732), had a wild first
day — base token **+649.60% over 24h**. A $10,000 LP position would
have ended at **$29,047 vs $42,480 holding**: IL **−35.55%** ate
$13,433 that even the 1.00% fee scenario ($6,674) could not repay.
Over 6h the same pool flipped (LP +$21 vs hold, fees covering a
−1.33% IL) — exactly the window-dependence PoolMath exists to show.
See `samples/sample-trending-warren-brkbx.html`. (That pool's quote
is a tokenised stock, neither SOL nor a stablecoin, so the report
declares its pair-ratio proxy on the page — read the flags.)

Built for the **Long Tail hackathon** (CoinGecko API × Superteam
Earn), **Trading & Financial Markets with CoinGecko Data** track.

## Screenshots

![PoolMath hero with the live worked example](samples/shots/poolmath-hero-enriched.png)

*The live demo's hero, with a worked example computed in the browser:
a $10,000 SOL/USDC position over 24h — LP ends $9,671.89 vs $9,529.00
holding, "LP beats holding".*

![Full PoolMath report for a $10,000 position](samples/shots/poolmath-full-enriched.png)

*The full report page for a $10,000 position: verdict per window with
LP-end vs hold-end balances, the impermanent-loss table, fee
scenarios, risk flags and the declared methodology.*

![Trending-pools comparison board](samples/shots/poolmath-board-enriched.png)

*The comparison board: the same h24 test run across the top trending
Solana pools at the same $10,000 size — LP end vs hold end and a
verdict per pool.*

## What makes this different

- **PoolMath tests LP positions. It is not a price-move
  explainer.** Different question (a pool pair plus a position
  size, not a token mint), different math (constant-product
  impermanent loss and fee scenarios, not price attribution).
- Solana LP explorers (e.g. BaniPool) read **actual on-chain fee
  accumulators** and centre on explorer features and forward APR
  estimates. PoolMath does neither: it is a standalone
  **pre-entry reality-check**, not a pool explorer.
- It uses **only CoinGecko API data** — no on-chain fee reads, no
  third-party aggregators — so every number in a report traces
  back to a CoinGecko response.
- Because the CoinGecko API doesn't publish pool fee tiers, fee
  income is shown as **three labelled scenarios (0.05% / 0.25% /
  1.00%)** rather than a single point estimate dressed up as fact.
- The windows are fixed (**h1 / h6 / h24**) and the position is a
  plain 50/50 entry, so results are comparable across pools.
- That comparability is used, not just claimed: the live demo runs
  the same h24 position test across the top trending pools and
  boards the results side by side — LP end vs hold end, the dollar
  difference, and the verdict for each pool at one position size —
  so a reader compares pools, not just one showcase. Clicking a
  pool on the board loads it into the full three-window tester.
- **Risk is presented before returns**: the IL table, thin-pool
  and pool-age flags, and the "what this does NOT model" box lead
  every report; the fee scenarios come after.

## Setup

Requirements: Python 3.11+ (standard library only — no dependencies
to install).

```bash
git clone <this repo>
cd poolmath
cp .env.example .env        # optional; see below
set -a; source .env; set +a # load the env vars into your shell
```

Configuration (all optional):

| Variable | Meaning |
| --- | --- |
| `COINGECKO_API_KEY` | CoinGecko Pro/Analyst API key. When set, all CoinGecko calls switch to `https://pro-api.coingecko.com` with this key. When unset, PoolMath runs keyless (see below). |
| `SOLANA_RPC_URL` | Solana JSON-RPC endpoint. Defaults to the public mainnet RPC. |

Run it:

```bash
python3 run.py --trending            # top trending Solana pool
python3 run.py --trending 3          # 3rd trending pool
python3 run.py --new                 # newest Solana pool
python3 run.py <POOL_ADDRESS>        # a specific pool
python3 run.py <TOKEN_MINT>          # largest listed pool for a mint
python3 run.py --trending --size 2500 --out out --serve 8000
```

Outputs land in `out/` (or `--out DIR`): `report.json` (canonical,
machine-readable) and `report.html` (a static page you can open,
host, or screenshot). Responses are cached for 120 s in `cache/` to
respect the keyless rate limit; `--no-cache` forces fresh fetches.

## How CoinGecko API is used

CoinGecko is PoolMath's market-data backbone. All access goes
through one client module (`poolmath/coingecko.py`) — the API-key
switch lives in exactly one place there.

| Endpoint | Used for |
| --- | --- |
| `GET /onchain/networks/solana/trending_pools` | `--trending [N]` pick; keyless pool discovery |
| `GET /onchain/networks/solana/new_pools` | `--new [N]` pick; keyless pool discovery |
| `GET /onchain/networks/solana/pools/{id}` | Per-pool lookup by address (with API key) |
| `GET /onchain/networks/solana/tokens/{mint}/pools` | A mint's pools; reference pool = largest by reserve (with API key) |
| `GET /coins/markets` (ids: solana) | SOL % change over 1h/24h — the quote side when the quote token is wrapped SOL |
| `GET /coins/solana/market_chart` (days=1) | Fallback for SOL's 6h % change, which `/coins/markets` does not publish; derived from the fetched price series and declared in the report |

The backtest itself is computed only from pool aggregates
(`price_change_percentage`, `volume_usd`, `reserve_in_usd` per
window) plus the SOL series above. The formulas are stated in every
report's Methodology section.

**Keyless mode.** With no API key, the classic endpoints and pool
*list* endpoints answer, but per-address onchain endpoints return
HTTP 401 (and list pagination beyond page 1 is key-only). So keyless
PoolMath searches the trending/new pool lists for the address/mint;
if it is not listed there, it falls back to the **GeckoTerminal
public API** — CoinGecko's onchain data product serving the same
data — and says so in the report's coverage note and source list.
Set `COINGECKO_API_KEY` and every call goes to CoinGecko directly.

Data attribution: every report page carries "Data from CoinGecko
API", and the JSON report lists every source URL with its fetch
timestamp.

## How Solana is used

PoolMath reads the chain itself (public Solana JSON-RPC,
`poolmath/solana.py`) for facts no market API can provide, about the
pool's **base-token mint**:

- `getAccountInfo` (jsonParsed) on the mint: decimals, total supply,
  and whether **mint authority** and **freeze authority** still exist
  or were revoked — a real risk signal before supplying liquidity.
- `getTokenSupply`: circulating/total supply cross-check.
- `getTokenLargestAccounts` (best effort): top-1 and top-10 holder
  concentration. The public RPC rate-limits this method hard, so when
  the chain refuses, the report states concentration is *unavailable*
  rather than estimating it. (Largest accounts include pool vaults,
  so when present the figure is labelled an upper bound.)

Solana is also the subject of the analysis itself: every pool,
price and volume figure is Solana onchain DEX data served by
CoinGecko's onchain endpoints.

## Methodology (declared on every report page)

- Pair price ratio per window:
  `r = (1 + base_pct_usd/100) / (1 + quote_pct_usd/100)`, where the
  base % is the pool aggregate's base-token USD change; the quote %
  is SOL's % change over the same window when the quote is wrapped
  SOL, **0%** when the quote is USDC/USDT, and — for any other quote
  token — the ratio is **proxied by the base USD change alone**,
  declared on the page.
- Impermanent loss (constant product):
  `IL% = (2·√r/(1+r) − 1) × 100`. Hold end value is computed from the
  50/50 split; LP end before fees = hold end × (1 + IL%).
- Fee income = window volume × fee rate × position / (reserve +
  position). **The pool's real fee tier is not in the API**, so fees
  are presented as three labelled scenarios — **0.05% / 0.25% /
  1.00%** — never as pool facts. The per-window verdict uses the mid
  scenario (0.25%).
- Verdict per window: net LP (incl. mid-scenario fees) vs holding,
  in USD and %.

**What PoolMath does NOT model** (also on every report page):
concentrated-liquidity ranges, the fee this DEX actually charges,
the price path inside a window (only endpoints are observable
keyless; OHLCV needs an API key), entry/exit gas, and MEV/exit risk.

## What PoolMath will not do

- It will not present a fee scenario as the pool's real fee tier.
- It will not fill gaps with estimates: missing data is reported as
  missing, with the reason.
- It holds no keys, signs nothing, and moves no funds. It is a
  read-only analyst, not financial advice.

## Project layout

```
run.py                  CLI entry point
poolmath/
  coingecko.py          CoinGecko client (the one API-key switch)
  solana.py             Solana RPC reads
  pools.py              Pool normalisation + known mints + fee scenarios
  analyze.py            Backtest engine (declared methodology)
  report.py             JSON + static HTML rendering
  cli.py                Orchestration
samples/                Real sample runs (JSON + HTML)
```

## Status

Phase 1 (working core) — built from 2 Dec 2026 for the hackathon.
Verified end-to-end keyless: `--trending [N]`, `--new [N]`, pool
address, and mint inputs (incl. the disclosed GeckoTerminal
fallback). Next: Analyst-key integration test (per-address endpoints
+ OHLCV price-path analysis), hosted live demo, screenshots, demo
video.
