"""PoolMath backtest engine — the honest methodology, in code.

For a hypothetical position of `size` USD, split 50/50 by value
between the pool's base and quote tokens at the start of a window
(h1 / h6 / h24), PoolMath computes, per window:

  pair price ratio   r = (1 + base_pct_usd/100) / (1 + quote_pct_usd/100)
  impermanent loss   IL% = (2*sqrt(r)/(1+r) - 1) * 100   (constant product)
  hold end value     size/2 * (1+base_pct/100) + size/2 * (1+quote_pct/100)
  LP end value       hold end * (1 + IL/100)             (before fees)
  fee income         window volume * fee_rate * size / (reserve + size)

Where each side's USD % change comes from:

  base token   CoinGecko pool aggregate `price_change_percentage`
               (that field IS the base token's USD price change).
  quote = wSOL SOL's % change over the same window (/coins/markets
               for h1/h24; h6 is not published there, so it is
               derived from a SOL/stable pool aggregate or from
               /coins/solana/market_chart — the report names which).
  quote = USDC/USDT   0% (stablecoin proxy, declared on the page).
  quote = anything else   the pair ratio is proxied by the base
               token's USD change alone (r = 1 + base_pct/100) and
               the quote side is held at 0% USD change. Declared on
               the page as a proxy, never presented as observed data.

Fee income uses THREE labelled scenarios (0.05% / 0.25% / 1.00%)
because the pool's real fee tier is not in the CoinGecko API. The
per-window verdict uses the mid scenario (0.25%).

Every number here is real fetched data or arithmetic on it. A window
whose inputs are missing is reported as "insufficient data", never
estimated.
"""

import math
from datetime import datetime, timezone

from .pools import FEE_MID, FEE_SCENARIOS, STABLES, WINDOWS, WINDOW_HOURS, WSOL

NOT_MODELLED = [
    "Concentrated-liquidity ranges: this is a constant-product (full-range) "
    "model. A concentrated position (e.g. Raydium CLMM / Orca Whirlpool "
    "in-range) would earn more fees and suffer different, often larger, "
    "impermanent loss.",
    "The fee this DEX actually charges on this pool: the real fee tier is "
    "not in the CoinGecko API, so fees are shown as three labelled "
    "scenarios (0.05% / 0.25% / 1.00%), not as pool facts.",
    "The price path inside the window: keyless data exposes only window "
    "endpoints (pool aggregates). OHLCV — which would show the path — "
    "requires an API key, so intra-window swings, and any rebalancing "
    "along them, are invisible here.",
    "Gas / transaction costs of entering and exiting the position, and "
    "any token transfer fees or taxes the base token itself may charge.",
    "MEV, failed-exit risk, and the possibility that the pool's quoted "
    "reserve cannot actually be exited at the quoted price (especially "
    "in thin pools).",
]

METHOD = [
    "Position: hypothetical, split 50/50 by value between base and quote "
    "token at window start, in the pool shown (the largest pool for the "
    "token when several are listed).",
    "Pair ratio r = (1 + base USD % change/100) / (1 + quote USD % "
    "change/100), from CoinGecko pool aggregates plus SOL's % change "
    "from /coins/markets when the quote is wrapped SOL; 0% when the "
    "quote is USDC/USDT; proxied by the base USD change alone when the "
    "quote is neither (declared on this page).",
    "Impermanent loss (constant product): IL% = (2*sqrt(r)/(1+r) - 1) "
    "* 100. Hold end = size/2*(base factor) + size/2*(quote factor); "
    "LP end before fees = hold end * (1 + IL/100).",
    "Fee income = window volume (this pool only) * fee scenario * "
    "size / (reserve + size) — the position's share of the pool. Three "
    "scenarios are shown because the pool's real fee tier is not in "
    "the API; the verdict uses the mid scenario (0.25%).",
    "Verdict per window: LP end incl. mid-scenario fees vs simply "
    "holding the same two tokens, in USD and %.",
]


def _side_label(mint, pool):
    if mint == WSOL:
        return "SOL (wrapped)"
    if mint in STABLES:
        return STABLES[mint]
    if mint == pool["base_mint"]:
        name = (pool["name"] or " / ").split("/")[0].strip()
        return name or mint[:8] + "…"
    if mint == pool["quote_mint"]:
        name = (pool["name"] or " / ").split("/")[-1].strip()
        return name or mint[:8] + "…"
    return mint[:8] + "…"


def _quote_pct(pool, window, sol_pcts):
    """(quote_pct_usd, source_label, is_proxy) for the quote side."""
    q = pool["quote_mint"]
    if q == WSOL:
        pct = (sol_pcts or {}).get(window)
        src = (sol_pcts or {}).get("_sources", {}).get(window, "")
        return pct, f"SOL % change ({src})" if src else "SOL % change", False
    if q in STABLES:
        return 0.0, f"{STABLES[q]} treated as 0% (stablecoin proxy)", False
    return None, ("unknown quote token — pair ratio proxied by the base "
                  "token's USD change alone; quote side held at 0% USD "
                  "change"), True


def _window_result(pool, window, size, sol_pcts):
    base_pct = pool["pct"].get(window)
    vol = pool["vol"].get(window)
    reserve = pool["reserve_usd"]
    res = {
        "window": window,
        "window_hours": WINDOW_HOURS[window],
        "base_pct_usd": base_pct,
        "volume_usd": vol,
        "reserve_usd": reserve,
        "status": "ok",
    }
    if base_pct is None:
        res["status"] = "insufficient data"
        res["note"] = ("CoinGecko returned no price_change_percentage "
                       f"for {window} for this pool, so this window "
                       "cannot be backtested. Not estimated.")
        return res

    quote_pct, quote_src, is_proxy = _quote_pct(pool, window, sol_pcts)
    res["quote_source"] = quote_src
    res["quote_is_proxy"] = is_proxy
    if is_proxy:
        r = 1.0 + base_pct / 100.0
        quote_factor = 1.0
        res["quote_pct_usd"] = 0.0
    else:
        if quote_pct is None:
            res["status"] = "insufficient data"
            res["note"] = (f"SOL's % change for {window} could not be "
                           "fetched, and the quote token is wrapped SOL, "
                           "so the pair ratio cannot be computed. "
                           "Not estimated.")
            return res
        res["quote_pct_usd"] = quote_pct
        quote_factor = 1.0 + quote_pct / 100.0
        r = (1.0 + base_pct / 100.0) / quote_factor
    if r <= 0:
        res["status"] = "insufficient data"
        res["note"] = ("Pair ratio computed as <= 0 (a token that went "
                       "to zero inside the window); the constant-product "
                       "formula is not meaningful there.")
        return res

    il_factor = 2.0 * math.sqrt(r) / (1.0 + r)
    il_pct = (il_factor - 1.0) * 100.0
    base_factor = 1.0 + base_pct / 100.0
    hold_end = size / 2.0 * base_factor + size / 2.0 * quote_factor
    lp_end_gross = hold_end * il_factor

    fees = {}
    for rate in FEE_SCENARIOS:
        key = f"{rate * 100:.2f}%"
        if vol is None or reserve is None or reserve + size <= 0:
            fees[key] = None
        else:
            fees[key] = vol * rate * size / (reserve + size)
    fee_mid = fees.get(f"{FEE_MID * 100:.2f}%")
    lp_net = None if fee_mid is None else lp_end_gross + fee_mid

    res.update({
        "pair_ratio_r": r,
        "il_pct": il_pct,
        "hold_end_usd": hold_end,
        "hold_return_pct": 100.0 * (hold_end - size) / size,
        "lp_end_before_fees_usd": lp_end_gross,
        "fee_scenarios_usd": fees,
        "fee_mid_usd": fee_mid,
        "lp_net_usd": lp_net,
        "lp_net_return_pct": (None if lp_net is None
                              else 100.0 * (lp_net - size) / size),
        "vs_hold_usd": (None if lp_net is None else lp_net - hold_end),
        "vs_hold_pct_of_hold": (None if lp_net is None or hold_end == 0
                                else 100.0 * (lp_net - hold_end) / hold_end),
    })
    if lp_net is None:
        res["verdict"] = ("fees unavailable (pool volume or reserve "
                          "missing for this window); LP-before-fees vs "
                          "hold shown only")
    elif res["vs_hold_usd"] >= 0:
        res["verdict"] = "LP beats holding"
    else:
        res["verdict"] = "holding beats LP"
    return res


def _pool_age_hours(pool, now=None):
    if not pool.get("created_at"):
        return None
    try:
        created = datetime.fromisoformat(
            pool["created_at"].replace("Z", "+00:00"))
    except ValueError:
        return None
    now = now or datetime.now(timezone.utc)
    return (now - created).total_seconds() / 3600.0


def analyze(pool, size, sol_pcts, onchain=None, coverage_note="",
            pool_source_note=""):
    """Build the PoolMath report dict. Pure function of its inputs."""
    windows = {w: _window_result(pool, w, size, sol_pcts) for w in WINDOWS}
    age_h = _pool_age_hours(pool)
    reserve = pool["reserve_usd"]

    flags = []
    if reserve is not None and reserve < 100_000:
        flags.append({
            "kind": "flag",
            "title": "Thin liquidity — reserve under $100k",
            "detail": (f"This pool holds ${reserve:,.0f} of reserve. In a "
                       "pool this thin, your own entry/exit moves the "
                       "price, quoted reserves may not be exitable at "
                       "the quoted price, and impermanent loss in "
                       "practice is usually worse than the endpoint "
                       "formula suggests."),
            "evidence": [["pool reserve", f"${reserve:,.0f}"],
                         ["position size", f"${size:,.0f}"],
                         ["position as % of pool after entry",
                          f"{100.0 * size / (reserve + size):.1f}%"]],
        })
    if reserve is not None and size >= 0.05 * reserve:
        flags.append({
            "kind": "flag",
            "title": "Position is large relative to this pool",
            "detail": (f"A ${size:,.0f} position is "
                       f"{100.0 * size / reserve:.1f}% of the pool's "
                       "current reserve. The fee-share formula assumes "
                       "the position joins at the current reserve; a "
                       "position this size would itself move the price "
                       "on entry."),
            "evidence": [["position / reserve",
                          f"{100.0 * size / reserve:.1f}%"]],
        })
    if age_h is not None:
        for w in WINDOWS:
            if windows[w]["status"] == "ok" and age_h < WINDOW_HOURS[w]:
                flags.append({
                    "kind": "flag",
                    "title": f"Pool is younger than the {w} window",
                    "detail": (f"This pool was created {age_h:.1f}h ago, "
                               f"so the {w} figures cover its whole "
                               "life — including its opening price "
                               "discovery — not a full window of "
                               "mature trading."),
                    "evidence": [["pool created", pool["created_at"]],
                                 ["pool age", f"{age_h:.1f}h"],
                                 ["window", w]],
                })
    flags.append({
        "kind": "caveat",
        "title": "Single-pool, endpoint-only backtest",
        "detail": ("All figures come from this one pool's CoinGecko "
                   "aggregates (price_change_percentage and volume_usd "
                   "per window). Volume in other pools of the same pair "
                   "earns this position nothing and is excluded; the "
                   "price path inside each window is not observable "
                   "keyless, so only window endpoints are modelled."),
        "evidence": [["reference pool", pool["address"] or "n/a"],
                     ["dex", pool["dex"] or "n/a"]],
    })
    if any(windows[w].get("quote_is_proxy") for w in WINDOWS):
        flags.append({
            "kind": "caveat",
            "title": "Quote-token proxy in use",
            "detail": ("The quote token is neither wrapped SOL nor a "
                       "known stablecoin, and its USD % change is not "
                       "in the fetched data. The pair ratio is proxied "
                       "by the base token's USD change alone and the "
                       "quote side is held at 0% USD change. Treat the "
                       "IL and hold figures as approximations."),
            "evidence": [["quote mint", pool["quote_mint"] or "n/a"]],
        })

    if onchain:
        auth = []
        auth.append("mint authority: "
                    + ("none (revoked)" if not onchain["mint_authority"]
                       else "still exists"))
        auth.append("freeze authority: "
                    + ("none (revoked)" if not onchain["freeze_authority"]
                       else "still exists"))
        ev = [["decimals", str(onchain["decimals"])],
              ["total supply", f"{onchain['supply_ui']:,.2f}"]]
        if onchain.get("largest"):
            lg = onchain["largest"]
            ev += [["largest account share (upper bound, incl. pool "
                    "vaults)", f"{lg['top1_pct']:.2f}%"],
                   ["top-10 accounts share", f"{lg['top10_pct']:.2f}%"]]
        else:
            ev.append(["holder concentration",
                       "unavailable — public RPC rate-limits "
                       "getTokenLargestAccounts"])
        flags.append({
            "kind": "onchain",
            "title": "Base-token mint facts (Solana RPC)",
            "detail": "; ".join(auth) + ".",
            "evidence": ev,
        })

    w24 = windows["h24"]
    if w24["status"] == "ok" and w24.get("vs_hold_usd") is not None:
        headline = (
            f"Over 24h, a ${size:,.0f} LP position in {pool['name']} "
            f"would have ended at ${w24['lp_net_usd']:,.0f} vs "
            f"${w24['hold_end_usd']:,.0f} holding — "
            f"{w24['verdict']} by ${abs(w24['vs_hold_usd']):,.0f} "
            f"(IL {w24['il_pct']:.2f}%, mid-scenario fees "
            f"${w24['fee_mid_usd']:,.0f}).")
    elif w24["status"] == "ok":
        headline = (
            f"Over 24h, {pool['name']} IL was {w24['il_pct']:.2f}%; "
            "fee income could not be computed from the fetched data.")
    else:
        headline = (f"24h backtest unavailable for {pool['name']} "
                    "(insufficient data); see per-window results.")

    return {
        "pool": {
            "address": pool["address"],
            "name": pool["name"],
            "dex": pool["dex"],
            "created_at": pool["created_at"],
            "age_hours": age_h,
            "base_mint": pool["base_mint"],
            "quote_mint": pool["quote_mint"],
            "base_label": _side_label(pool["base_mint"], pool),
            "quote_label": _side_label(pool["quote_mint"], pool),
            "price_usd": pool["price_usd"],
            "reserve_usd": reserve,
            "fdv_usd": pool["fdv_usd"],
        },
        "position_size_usd": size,
        "generated_at_utc": datetime.now(timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "headline": headline,
        "windows": windows,
        "flags": flags,
        "coverage_note": coverage_note,
        "pool_source_note": pool_source_note,
        "method": METHOD,
        "not_modelled": NOT_MODELLED,
    }
