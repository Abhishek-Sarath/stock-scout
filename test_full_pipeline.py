# test_full_pipeline.py
# Purpose: Run Module 0 -> 1 -> 2 end-to-end on the real universe,
# to catch edge cases that single-ticker tests (RELIANCE, HDFCBANK) can't.

import json
import time

from config.config import UNIVERSE_PATH
from modules.module0_setup import load_universe, check_market_regime, get_index_data
from modules.module1_screener import (
    run_liquidity_filter,
    run_technical_filter,
    run_fundamental_filter,
)
from modules.module2_enricher import enrich_stock


def main():
    print("=== MODULE 0 ===")
    universe = load_universe(UNIVERSE_PATH)
    if universe is None:
        print("Universe failed to load — aborting.")
        return

    regime = check_market_regime()
    index_data = get_index_data()

    print("\n=== MODULE 1 — Stage 0: Liquidity ===")
    liquid = run_liquidity_filter(universe)

    print("\n=== MODULE 1 — Stage 1: Technical ===")
    technical_pass = run_technical_filter(liquid, regime)

    print("\n=== MODULE 1 — Stage 2: Fundamental ===")
    df_strict, df_borderline = run_fundamental_filter(technical_pass)

    print(f"\nTotal shortlisted: {len(df_strict)} strict + {len(df_borderline)} borderline")

    print("\n=== MODULE 2 — Enrichment ===")
    enriched_results = []
    errors = []

    all_shortlisted = list(df_strict.iterrows()) + list(df_borderline.iterrows())

    for i, (_, row) in enumerate(all_shortlisted, start=1):
        ticker = row['ticker']
        print(f"Enriching {i} of {len(all_shortlisted)}: {ticker}...")
        try:
            enriched = enrich_stock(row, index_data)
            enriched_results.append(enriched)
        except Exception as e:
            print(f"  FAILED: {ticker} — {e}")
            errors.append((ticker, str(e)))
        time.sleep(1)  # be polite to yfinance across ~25-40 sequential stocks

    print(f"\n=== DONE: {len(enriched_results)} enriched, {len(errors)} failed ===")
    if errors:
        print("Failures:")
        for ticker, err in errors:
            print(f"  {ticker}: {err}")

    try:
        with open("test_output.json", "w") as f:
            json.dump(enriched_results, f, indent=2, default=str)
        print("\nSaved test_output.json successfully — no serialization errors.")
    except TypeError as e:
        print(f"\nJSON SERIALIZATION FAILED: {e}")
        print("This means at least one enriched stock still has a non-JSON-safe type.")


if __name__ == "__main__":
    main()
