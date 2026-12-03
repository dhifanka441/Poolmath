"""PoolMath — LP reality check for Solana pools.

Backtests a hypothetical LP position over a pool's observable
windows (h1 / h6 / h24): estimated fee income vs impermanent loss vs
simply holding, computed only from CoinGecko pool aggregates and
Solana RPC reads, with the risk side first-class.
"""
