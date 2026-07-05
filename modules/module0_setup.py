# module0_setup.py
# Purpose: Load the Nifty 500 universe, fetch index data, check market regime
#
# Functions:
# 1. load_universe() — reads ind_nifty500list.csv, returns a DataFrame
# 2. check_market_regime() — fetches Nifty 50, checks if above/below 50 DMA

import pandas as pd
import yfinance as yf

from config.config import NIFTY50_DMA_PERIOD, NIFTY50_TICKER, UNIVERSE_PATH


def load_universe():
    """Load the Nifty 500 stock universe from CSV."""
    try:
        df = pd.read_csv(UNIVERSE_PATH)
    except FileNotFoundError:
        print(
            f"Error: Universe file not found at '{UNIVERSE_PATH}'. "
            "Please ensure the CSV exists at the configured path."
        )
        return None

    df = df[["Symbol", "Company Name", "Industry"]].rename(
        columns={
            "Symbol": "ticker",
            "Company Name": "company_name",
            "Industry": "sector",
        }
    )

    print(f"Loaded {len(df)} stocks.")
    return df


def check_market_regime():
    """Fetch Nifty 50 data and classify market as BULL or CORRECTION."""
    data = yf.Ticker(NIFTY50_TICKER).history(period="100d")

    close = data["Close"]
    dma = close.rolling(NIFTY50_DMA_PERIOD).mean()

    latest_close = close.iloc[-1]
    latest_dma = dma.iloc[-1]

    if latest_close > latest_dma:
        print("BULL")
        return "BULL"

    print("CORRECTION")
    return "CORRECTION"
