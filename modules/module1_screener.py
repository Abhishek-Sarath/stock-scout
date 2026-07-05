# module1_screener.py
# Purpose: Filter Nifty 500 down to high quality oversold stocks
#
# Stage 0: Liquidity filter — market cap and volume
# Stage 1: Technical filter — RSI, 200 DMA, ATH distance
# Stage 2: Fundamental filter — ROE, D/E, FCF

import pandas as pd
import yfinance as yf

from config.config import MIN_ADTV_CR, MIN_MARKET_CAP_CR
from modules.module0_setup import check_market_regime, load_universe


def run_liquidity_filter(df):
    """Filter universe to stocks meeting minimum market cap and ADTV thresholds."""
    starting_count = len(df)
    working = df.copy()
    working["yf_ticker"] = working["ticker"].apply(
        lambda t: f"{t}.NS" if not str(t).endswith(".NS") else str(t)
    )

    tickers = working["yf_ticker"].tolist()
    price_data = yf.download(
        tickers,
        period="30d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    passed_indices = []
    ticker_count = len(tickers)

    for idx, row in working.iterrows():
        yf_ticker = row["yf_ticker"]

        if ticker_count == 1:
            ohlcv = price_data
        elif (
            isinstance(price_data.columns, pd.MultiIndex)
            and yf_ticker in price_data.columns.get_level_values(0)
        ):
            ohlcv = price_data[yf_ticker]
        else:
            continue

        if ohlcv.empty or ohlcv["Close"].dropna().empty:
            continue

        avg_volume = ohlcv["Volume"].mean()
        avg_close = ohlcv["Close"].mean()
        if pd.isna(avg_volume) or pd.isna(avg_close):
            continue

        adtv_cr = (avg_volume * avg_close) / 1e7

        market_cap = yf.Ticker(yf_ticker).info.get("marketCap")
        if market_cap is None:
            continue

        market_cap_cr = market_cap / 1e7
        if market_cap_cr > MIN_MARKET_CAP_CR and adtv_cr > MIN_ADTV_CR:
            passed_indices.append(idx)

    filtered = (
        working.loc[passed_indices]
        .drop(columns=["yf_ticker"])
        .reset_index(drop=True)
    )
    passed_count = len(filtered)
    dropped_count = starting_count - passed_count

    print(f"{passed_count} stocks passed liquidity filter.")
    print(f"{dropped_count} stocks dropped.")

    return filtered
