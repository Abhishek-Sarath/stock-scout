# module0_setup.py
# Purpose: Load stock universe, fetch index data, check market regime
#
# Runs once at the start of each pipeline execution.

import pandas as pd
import yfinance as yf

from config.config import NIFTY50_TICKER, NIFTY50_DMA_PERIOD


def load_universe(path):
    """
    Load the Nifty 500 stock universe from CSV.

    Returns a DataFrame with columns [ticker, company_name, sector],
    or None if the file is missing or malformed.
    """
    try:
        df = pd.read_csv(path)
    except FileNotFoundError:
        print(
            f"Error: Universe file not found at '{path}'. "
            "Please ensure the CSV exists at the configured path."
        )
        return None

    try:
        df = df[["Symbol", "Company Name", "Industry"]].rename(
            columns={
                "Symbol": "ticker",
                "Company Name": "company_name",
                "Industry": "sector",
            }
        )
    except KeyError as e:
        print(
            f"Error: expected column missing from universe CSV — {e}. "
            f"Columns found: {list(df.columns)}"
        )
        return None

    print(f"Loaded {len(df)} stocks.")
    return df


def check_market_regime():
    """
    Fetch Nifty 50 data and classify market as BULL or CORRECTION,
    based on latest close vs the 50 DMA.

    Raises RuntimeError if the yfinance fetch fails.
    Raises ValueError if there isn't enough data to compute the DMA
    (this is a data-quality problem, not a market signal — never
    silently guess in that case, since regime drives RSI thresholds
    for the entire screener).
    """
    try:
        data = yf.Ticker(NIFTY50_TICKER).history(period="100d")
    except Exception as e:
        raise RuntimeError(f"Failed to fetch Nifty 50 data: {e}") from e

    if data.empty:
        raise RuntimeError("Nifty 50 fetch returned no data.")

    close = data["Close"]
    dma = close.rolling(NIFTY50_DMA_PERIOD).mean()

    latest_close = close.iloc[-1]
    latest_dma = dma.iloc[-1]

    if pd.isna(latest_dma):
        raise ValueError(
            f"Insufficient data to calculate {NIFTY50_DMA_PERIOD} DMA — "
            f"only {len(close)} rows returned."
        )

    regime = "BULL" if latest_close > latest_dma else "CORRECTION"
    print(regime)
    return regime

def get_index_data():
    """Fetch Nifty 500 and all sector indices once for reuse in enrichment loop."""
    from datetime import datetime, timedelta
    end = datetime.today()
    start = end - timedelta(days=365)

    indices = {
        'nifty500': '^CRSLDX',
        'metal': '^CNXMETAL',
        'auto': '^CNXAUTO',
        'pharma': '^CNXPHARMA',
        'it': '^CNXIT',
        'fmcg': '^CNXFMCG',
        'bank': '^NSEBANK',
        'energy': '^CNXENERGY',
        'consumption': '^CNXCONSUM',
        'infra': '^CNXINFRA',
        'realty': '^CNXREALTY',
    }

    index_data = {}
    for name, ticker in indices.items():
        try:
            df = yf.download(ticker, start=start, end=end, progress=False)
            index_data[name] = df['Close'].squeeze()
        except Exception:
            index_data[name] = None
            print(f"WARNING: Could not fetch index data for {ticker}")

    print(f"Fetched {sum(v is not None for v in index_data.values())} index series.")
    return index_data