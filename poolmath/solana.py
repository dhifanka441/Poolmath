"""Solana onchain reads for PoolMath (public JSON-RPC, stdlib only).

PoolMath's Solana integration is read-only chain data that market
APIs cannot give us: the base token mint's own facts (decimals,
total supply, whether mint/freeze authority still exists) — a
first-class risk input for any LP decision.

Reality check (verified 2026-12-02, via the sibling MoveScope
project): the public mainnet RPC rate-limits
getTokenLargestAccounts hard (HTTP 429 "Too many requests for a
specific RPC call"), and free tiers of the obvious alternative RPCs
refuse it too. So concentration is attempted best-effort and, when
the chain refuses, the report states plainly that it is unavailable.
PoolMath never estimates a number it could not read.

The RPC endpoint can be overridden with SOLANA_RPC_URL.
"""

import http.client
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
UA = {"User-Agent": "poolmath/0.1", "Content-Type": "application/json"}


def _utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SolanaRPC:
    def __init__(self):
        self.url = os.environ.get("SOLANA_RPC_URL", DEFAULT_RPC)
        self.sources = []

    def call(self, method, params, attempts=3):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method,
                   "params": params}
        last_err = None
        for i in range(attempts):
            req = urllib.request.Request(
                self.url, data=json.dumps(payload).encode(), headers=UA)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read())
            except (urllib.error.URLError, TimeoutError, OSError,
                    http.client.HTTPException) as e:
                # OSError covers RemoteDisconnected / connection resets
                # from the public RPC, which are not URLError subclasses.
                last_err = str(e)
                time.sleep(3 * (i + 1))
                continue
            if "error" in data:
                last_err = json.dumps(data["error"])
                # 429-style throttles sometimes clear after a pause
                time.sleep(4 * (i + 1))
                continue
            self.sources.append({
                "kind": "solana_rpc", "url": self.url, "method": method,
                "fetched_at_utc": _utcnow(), "from_cache": False})
            return data["result"]
        raise RuntimeError(f"RPC {method} failed: {last_err}")

    def mint_info(self, mint):
        """Decimals, supply, mint/freeze authority for a mint address."""
        acc = self.call("getAccountInfo",
                        [mint, {"encoding": "jsonParsed"}])
        info = acc["value"]["data"]["parsed"]["info"]
        supply = self.call("getTokenSupply", [mint])["value"]
        return {
            "decimals": info["decimals"],
            "supply_raw": info["supply"],
            "supply_ui": float(supply["uiAmountString"]),
            "mint_authority": info.get("mintAuthority"),
            "freeze_authority": info.get("freezeAuthority"),
        }

    def largest_accounts(self, mint, supply_ui):
        """Top-holder concentration, or None when the RPC refuses.

        Note: the largest accounts include pool/DEX vault accounts, so
        this is an upper bound on holder concentration, and the report
        labels it that way.
        """
        try:
            res = self.call("getTokenLargestAccounts", [mint], attempts=2)
        except RuntimeError:
            return None
        amounts = sorted((float(a["uiAmountString"]) for a in res["value"]),
                         reverse=True)
        if not amounts or supply_ui <= 0:
            return None
        return {
            "accounts_returned": len(amounts),
            "top1_pct": 100.0 * amounts[0] / supply_ui,
            "top10_pct": 100.0 * sum(amounts[:10]) / supply_ui,
        }
