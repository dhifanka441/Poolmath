"""PoolMath CLI.

    python3 run.py --trending [N]     Nth trending Solana pool (default 1)
    python3 run.py --new [N]          Nth newest Solana pool (default 1)
    python3 run.py <POOL_ADDRESS_OR_MINT> [--size 10000]

Fetch order and data strategy
-----------------------------
1. Pool resolution:
   - --trending / --new: CoinGecko onchain Solana pool lists (keyless).
   - Address/mint: with COINGECKO_API_KEY, CoinGecko per-address
     endpoints. Keyless, the trending + new lists are searched first
     (per-address endpoints are 401 keyless); if the pool/mint is not
     listed there, fall back to the GeckoTerminal public API —
     disclosed in the report's coverage note and source list.
2. Quote-side % change: SOL via /coins/markets when the quote is
   wrapped SOL (h6 derived as declared in analyze.py), 0% for
   USDC/USDT, proxy for anything else.
3. Onchain facts: Solana public RPC (base mint info; holder
   concentration best-effort).
4. Backtest (analyze.py) -> report.json + report.html.
"""

import argparse
import sys
from pathlib import Path

from .analyze import analyze
from .coingecko import CoinGeckoClient, CoinGeckoError
from .pools import STABLES, WSOL, normalize_pool
from .report import render_html, to_json
from .solana import SolanaRPC


def _largest(pools):
    return max(pools, key=lambda p: p["reserve_usd"] or 0)


def fetch_lists(client):
    """Trending + new Solana pool lists, page 1 (the keyless limit)."""
    trending, new = [], []
    try:
        trending = [normalize_pool(r)
                    for r in client.trending_pools(1).get("data", [])]
    except CoinGeckoError as e:
        print(f"Trending pool list failed: {e}", file=sys.stderr)
    try:
        new = [normalize_pool(r)
               for r in client.new_pools(1).get("data", [])]
    except CoinGeckoError as e:
        print(f"New pool list failed: {e}", file=sys.stderr)
    return trending, new


def sol_pct_series(client, pools_seen):
    """SOL % change per window, with the source of each declared.

    h1/h24 come from /coins/markets. That endpoint does not publish a
    6h figure, so h6 is derived, in order of preference:
      1. a SOL/stable pool aggregate already fetched (its base-token
         price change IS SOL's USD change when the quote is a stable);
      2. /coins/solana/market_chart (last price vs the price ~6h
         earlier in the same fetched series).
    Returns {"h1":…, "h6":…, "h24":…, "_sources": {window: label}}.
    """
    pcts = {"_sources": {}}
    rows = client.sol_markets()
    if rows:
        row = rows[0]
        for w, key in (("h1", "price_change_percentage_1h_in_currency"),
                       ("h24", "price_change_percentage_24h_in_currency")):
            v = row.get(key)
            if v is not None:
                pcts[w] = float(v)
                pcts["_sources"][w] = "CoinGecko /coins/markets"
    for p in pools_seen:
        if p["base_mint"] == WSOL and p["quote_mint"] in STABLES \
                and p["pct"].get("h6") is not None:
            pcts["h6"] = p["pct"]["h6"]
            pcts["_sources"]["h6"] = (
                f"CoinGecko pool aggregate of SOL/stable pool "
                f"{p['name']}")
            break
    missing = [w for w in ("h1", "h6", "h24") if pcts.get(w) is None]
    if missing:
        try:
            prices = client.sol_market_chart_1d().get("prices", [])
            if len(prices) >= 2:
                last_ts, last_px = prices[-1]
                for w in missing:
                    hours = {"h1": 1, "h6": 6, "h24": 24}[w]
                    target = last_ts - hours * 3600 * 1000
                    past = min(prices, key=lambda pt: abs(pt[0] - target))
                    if past[1]:
                        pcts[w] = 100.0 * (last_px / past[1] - 1.0)
                        pcts["_sources"][w] = (
                            "CoinGecko /coins/solana/market_chart "
                            "(derived from fetched price series)")
        except CoinGeckoError as e:
            print(f"SOL market_chart fallback failed: {e}",
                  file=sys.stderr)
    return pcts


def resolve_target(client, target):
    """Resolve a pool address or token mint to (pool, coverage, source).

    Searches the keyless CoinGecko lists first (or the keyed
    per-address endpoints when a key is configured), then the
    GeckoTerminal public API, always disclosed.
    """
    if client.api_key:
        try:
            raw = client.pool_keyed(target).get("data")
            if raw:
                return (normalize_pool(raw),
                        "CoinGecko per-pool endpoint (API key).",
                        "CoinGecko API")
        except CoinGeckoError:
            pass
        try:
            pools = [normalize_pool(r) for r in
                     client.token_pools_keyed(target).get("data", [])]
            if pools:
                return (_largest(pools),
                        "CoinGecko per-token pools endpoint (API key); "
                        "reference pool = largest by reserve.",
                        "CoinGecko API")
        except CoinGeckoError:
            pass

    trending, new = fetch_lists(client)
    listed = trending + new
    for p in listed:
        if p["address"] == target:
            return (p,
                    "Keyless mode: pool found by address in CoinGecko's "
                    "trending/new Solana pool lists (per-address "
                    "endpoints require an API key).",
                    "CoinGecko API")
    matches = [p for p in listed
               if target in (p["base_mint"], p["quote_mint"])]
    if matches:
        return (_largest(matches),
                "Keyless mode: mint found in CoinGecko's trending/new "
                "Solana pool lists; reference pool = largest by "
                "reserve among the listed pools (coverage may be "
                "partial — deeper list pages require an API key).",
                "CoinGecko API")

    # GeckoTerminal public fallback (disclosed, never silent).
    try:
        raw = client.gt_pool(target).get("data")
        if raw:
            return (normalize_pool(raw),
                    "Keyless mode: pool not present in CoinGecko's "
                    "trending/new pool lists, so it was fetched from "
                    "the GeckoTerminal public API (CoinGecko's onchain "
                    "data product).",
                    "GeckoTerminal public API")
    except CoinGeckoError:
        pass
    try:
        pools = [normalize_pool(r)
                 for r in client.gt_token_pools(target).get("data", [])]
        if pools:
            return (_largest(pools),
                    "Keyless mode: mint not present in CoinGecko's "
                    "trending/new pool lists, so its pools came from "
                    "the GeckoTerminal public API (CoinGecko's onchain "
                    "data product); reference pool = largest by "
                    "reserve.",
                    "GeckoTerminal public API")
    except CoinGeckoError:
        pass
    raise SystemExit(
        f"Could not resolve {target} as a Solana pool address or token "
        "mint from CoinGecko (keyless lists) or the GeckoTerminal "
        "public API. With a COINGECKO_API_KEY, per-address lookups "
        "cover any pool.")


def run(target=None, trending=None, new=None, size=10000.0,
        out_dir="out", use_cache=True, cache_ttl=120):
    root = Path(__file__).resolve().parent.parent
    client = CoinGeckoClient(cache_dir=root / "cache",
                             cache_ttl=cache_ttl, use_cache=use_cache)
    rpc = SolanaRPC()

    pools_seen = []
    if trending is not None or new is not None:
        t_list, n_list = fetch_lists(client)
        pools_seen = t_list + n_list
        lst, kind = (t_list, "trending") if trending is not None \
            else (n_list, "new")
        idx = (trending if trending is not None else new)
        if not (1 <= idx <= len(lst)):
            raise SystemExit(
                f"--{kind} {idx} is out of range: the keyless list "
                f"returned {len(lst)} pools.")
        pool = lst[idx - 1]
        coverage = (f"Pool #{idx} from CoinGecko's {kind} Solana pool "
                    "list (page 1 — the keyless limit).")
        source_note = "Pool data served by the CoinGecko API."
        print(f"{kind.capitalize()} pick #{idx}: {pool['name']}")
    else:
        pool, coverage, src = resolve_target(client, target)
        source_note = f"Pool data served by the {src}."
        pools_seen = [pool]
        print(f"Resolved: {pool['name']} ({pool['address']}) via {src}")

    # Quote-side series, only fetched when the quote is wrapped SOL.
    sol_pcts = {}
    if pool["quote_mint"] == WSOL:
        sol_pcts = sol_pct_series(client, pools_seen)

    # Onchain facts for the base mint (best effort).
    onchain = None
    rpc_failed = False
    try:
        onchain = rpc.mint_info(pool["base_mint"])
        onchain["largest"] = rpc.largest_accounts(
            pool["base_mint"], onchain["supply_ui"])
    except RuntimeError as e:
        rpc_failed = True
        print(f"Solana RPC read failed: {e}", file=sys.stderr)

    report = analyze(pool, size, sol_pcts, onchain=onchain,
                     coverage_note=coverage, pool_source_note=source_note)
    if rpc_failed:
        report["flags"].append({
            "kind": "caveat",
            "title": "Onchain mint facts unavailable",
            "detail": ("The Solana public RPC read for the base mint "
                       "failed, so mint/freeze authority and supply "
                       "are not shown. Not estimated."),
            "evidence": [["base mint", pool["base_mint"]]],
        })
    report["sources"] = client.sources + rpc.sources

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(to_json(report))
    (out / "report.html").write_text(render_html(report))
    print(report["headline"])
    print(f"Wrote {out / 'report.json'} and {out / 'report.html'}")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="PoolMath — LP reality check for Solana pools: "
                    "fees vs impermanent loss vs holding.")
    ap.add_argument("target", nargs="?",
                    help="Solana pool address or token mint")
    ap.add_argument("--trending", nargs="?", const=1, type=int,
                    default=None, metavar="N",
                    help="Nth pool from the trending Solana list "
                         "(default: 1, the top pool)")
    ap.add_argument("--new", nargs="?", const=1, type=int, default=None,
                    metavar="N",
                    help="Nth pool from the new Solana list (default: 1)")
    ap.add_argument("--size", type=float, default=10000.0,
                    help="hypothetical position size in USD "
                         "(default: 10000)")
    ap.add_argument("--out", default="out", help="output directory")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--serve", type=int, metavar="PORT",
                    help="after writing, serve the output dir locally")
    args = ap.parse_args(argv)
    modes = sum(x is not None for x in
                (args.target, args.trending, args.new))
    if modes != 1:
        ap.error("give exactly one of: a pool address / mint, "
                 "--trending [N], or --new [N]")
    if args.size <= 0:
        ap.error("--size must be positive")
    run(target=args.target, trending=args.trending, new=args.new,
        size=args.size, out_dir=args.out, use_cache=not args.no_cache)
    if args.serve:
        import functools
        import http.server
        handler = functools.partial(
            http.server.SimpleHTTPRequestHandler, directory=args.out)
        print(f"Serving {args.out} at http://127.0.0.1:{args.serve}/"
              f"report.html (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(
            ("127.0.0.1", args.serve), handler).serve_forever()


if __name__ == "__main__":
    main()
