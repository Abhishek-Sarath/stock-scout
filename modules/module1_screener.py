# module1_screener.py
# Purpose: Filter Nifty 500 down to high quality oversold stocks
#
# Stage 0: Liquidity filter — market cap and volume
# Stage 1: Technical filter — RSI, 200 DMA, ATH distance
# Stage 2: Fundamental filter — ROE, D/E, FCF

import pandas as pd
import yfinance as yf

from config.config import (
    ATH_DROP_AUTO_BORDERLINE,
    ATH_DROP_MAX_HARD,
    ATH_DROP_MIN_PCT,
    DMA_PERIOD,
    DMA_SLOPE_LOOKBACK,
    MIN_ADTV_CR,
    MIN_MARKET_CAP_CR,
    PCT_FROM_52W_LOW_MAX,
    REGIME_RSI_BULL,
    REGIME_RSI_CORRECTION,
    RSI_PERIOD,
    TECHNICAL_MIN_SIGNALS,
)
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


def _extract_ticker_ohlcv(price_data, yf_ticker, ticker_count):
    if ticker_count == 1:
        return price_data
    if (
        isinstance(price_data.columns, pd.MultiIndex)
        and yf_ticker in price_data.columns.get_level_values(0)
    ):
        return price_data[yf_ticker]
    return None


def _compute_rsi(close, period):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi.iloc[-1]


def run_technical_filter(df, regime):
    """Filter stocks using RSI, 52-week range, ATH distance, and 200 DMA signals."""
    rsi_threshold = (
        REGIME_RSI_BULL if regime == "BULL" else REGIME_RSI_CORRECTION
    )

    working = df.copy()
    working["yf_ticker"] = working["ticker"].apply(
        lambda t: f"{t}.NS" if not str(t).endswith(".NS") else str(t)
    )

    tickers = working["yf_ticker"].tolist()
    price_data = yf.download(
        tickers,
        period="1y",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    passed_rows = []
    ticker_count = len(tickers)
    min_history = DMA_PERIOD + DMA_SLOPE_LOOKBACK

    for _, row in working.iterrows():
        yf_ticker = row["yf_ticker"]
        ohlcv = _extract_ticker_ohlcv(price_data, yf_ticker, ticker_count)
        if ohlcv is None or ohlcv.empty:
            continue

        close = ohlcv["Close"].dropna()
        high = ohlcv["High"].dropna()
        low = ohlcv["Low"].dropna()
        if len(close) < min_history:
            continue

        rsi = _compute_rsi(close, RSI_PERIOD)
        dma_200 = close.rolling(DMA_PERIOD).mean()
        current_close = close.iloc[-1]
        current_dma = dma_200.iloc[-1]
        prior_dma = dma_200.iloc[-DMA_SLOPE_LOOKBACK]

        week52_high = high.tail(252).max()
        week52_low = low.tail(252).min()
        ath = close.max()
        ath_drop_pct = (ath - current_close) / ath * 100

        if ath_drop_pct > ATH_DROP_MAX_HARD:
            continue

        pct_from_52w_low = (current_close - week52_low) / week52_low * 100

        signal_rsi = rsi <= rsi_threshold
        signal_52w = pct_from_52w_low <= PCT_FROM_52W_LOW_MAX
        signal_ath = ath_drop_pct >= ATH_DROP_MIN_PCT
        signal_dma = current_close < current_dma and current_dma > prior_dma
        signal_count = sum([signal_rsi, signal_52w, signal_ath, signal_dma])

        if signal_count < TECHNICAL_MIN_SIGNALS:
            continue

        result = row.drop(labels=["yf_ticker"]).copy()
        result["signal_rsi"] = signal_rsi
        result["signal_52w"] = signal_52w
        result["signal_ath"] = signal_ath
        result["signal_dma"] = signal_dma
        result["signal_count"] = signal_count
        result["borderline_ath"] = (
            ATH_DROP_AUTO_BORDERLINE <= ath_drop_pct <= ATH_DROP_MAX_HARD
        )
        passed_rows.append(result)

    filtered = pd.DataFrame(passed_rows).reset_index(drop=True)

    print(f"{len(filtered)} stocks passed technical filter.")

    return filtered
