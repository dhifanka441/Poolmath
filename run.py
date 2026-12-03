#!/usr/bin/env python3
"""PoolMath entry point.

    python3 run.py --trending [N]           Nth trending Solana pool
    python3 run.py --new [N]                Nth newest Solana pool
    python3 run.py <POOL_ADDRESS_OR_MINT> [--size 10000] [--out DIR]

Writes report.json and report.html into the output dir (default out/).
See README.md for setup, methodology and how the data is used.
"""
from poolmath.cli import main

if __name__ == "__main__":
    main()
