"""Pool normalisation and the well-known Solana mints PoolMath
reason about.

`normalize_pool` is adapted from MoveScope's analyze.py — CoinGecko's
onchain endpoints and the GeckoTerminal public API return the same
JSON:API pool shape, so one normaliser serves both (and the report
always discloses which API actually served a given pool).
"""

# Well-known Solana mints (mainnet).
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC: "USDC", USDT: "USDT"}

# Windows PoolMath backtests, in pool-aggregate key form.
WINDOWS = ["h1", "h6", "h24"]
WINDOW_HOURS = {"h1": 1, "h6": 6, "h24": 24}
VOL_KEYS = ["m5", "m15", "m30", "h1", "h6", "h24"]

# The pool's real fee tier is NOT in the CoinGecko API. These are
# labelled scenarios, never pool facts (see analyze.py / report page).
FEE_SCENARIOS = [0.0005, 0.0025, 0.01]       # 0.05% / 0.25% / 1.00%
FEE_MID = 0.0025                             # verdict uses the mid one


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize_pool(raw):
    a = raw.get("attributes", {})
    rel = raw.get("relationships", {})

    def mint_of(side):
        rid = (rel.get(side, {}).get("data") or {}).get("id", "")
        return rid.split("_", 1)[1] if "_" in rid else rid

    return {
        "address": a.get("address"),
        "name": a.get("name"),
        "dex": (rel.get("dex", {}).get("data") or {}).get("id"),
        "created_at": a.get("pool_created_at"),
        "base_mint": mint_of("base_token"),
        "quote_mint": mint_of("quote_token"),
        "price_usd": _f(a.get("base_token_price_usd")),
        "reserve_usd": _f(a.get("reserve_in_usd")),
        "fdv_usd": _f(a.get("fdv_usd")),
        "market_cap_usd": _f(a.get("market_cap_usd")),
        "pct": {k: _f((a.get("price_change_percentage") or {}).get(k))
                for k in VOL_KEYS},
        "vol": {k: _f((a.get("volume_usd") or {}).get(k))
                for k in VOL_KEYS},
        "txns": a.get("transactions") or {},
    }
