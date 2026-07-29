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
        period="5y",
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

from config.config import (
    ROE_MIN_STRICT, ROE_MIN_BORDERLINE,
    DE_MAX_DEFAULT, DE_MAX_CAPEX_HEAVY,
    FUNDAMENTAL_MIN_STRICT, FUNDAMENTAL_MIN_BORDERLINE
)

CAPEX_HEAVY_SECTORS = [
    'Power', 'Construction', 'Construction Materials',
    'Realty', 'Capital Goods', 'Metals & Mining',
    'Oil Gas & Consumable Fuels'
]

FINANCIAL_SECTORS = ['Financial Services']

def _get_fundamentals(ticker):
    """Fetch and calculate fundamental metrics for one stock."""
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        fin = stock.financials
        bs = stock.balance_sheet
        cf = stock.cashflow

        equities = bs.loc['Stockholders Equity'].iloc[:3]
        equity = equities.iloc[0]

        # Negative or zero equity makes ROE and D/E meaningless —
        # a negative D/E from negative equity can pass a naive
        # "< threshold" check even for an insolvent company.
        if equity <= 0 or (equities <= 0).any():
            return {
                'roe_3yr': None, 'de_current': None, 'de_trend': None,
                'fcf_cr': None, 'rev_growth_pct': None, 'op_growth_pct': None,
                'margin_trend': None, 'data_completeness': 'PARTIAL',
                'manual_review': 'Negative or zero equity — ROE/D-E invalid'
            }

        # ROE 3yr average
        net_incomes = fin.loc['Net Income'].iloc[:3]
        roe_3yr = ((net_incomes / equities) * 100).mean()

        # D/E current
        total_debt = bs.loc['Total Debt'].iloc[0]
        de_current = total_debt / equity

        # D/E trend
        de_years = bs.loc['Total Debt'].iloc[:3] / equities
        if de_years.iloc[0] < de_years.iloc[1]:
            de_trend = 'IMPROVING'
        elif de_years.iloc[0] > de_years.iloc[1]:
            de_trend = 'DETERIORATING'
        else:
            de_trend = 'STABLE'

        # FCF
        fcf = cf.loc['Free Cash Flow'].iloc[0]
        fcf_cr = fcf / 1e7

        # Revenue growth
        rev_latest = fin.loc['Total Revenue'].iloc[0]
        rev_prior = fin.loc['Total Revenue'].iloc[1]
        rev_growth = (rev_latest - rev_prior) / rev_prior * 100

        # Operating profit growth
        op_latest = fin.loc['Operating Income'].iloc[0]
        op_prior = fin.loc['Operating Income'].iloc[1]
        op_growth = (op_latest - op_prior) / op_prior * 100

        # Margin trend
        revenue = fin.loc['Total Revenue']
        op_income = fin.loc['Operating Income']
        margins = (op_income / revenue * 100).iloc[:3]
        if margins.iloc[0] > margins.iloc[1]:
            margin_trend = 'EXPANDING'
        elif margins.iloc[0] < margins.iloc[1]:
            margin_trend = 'CONTRACTING'
        else:
            margin_trend = 'STABLE'

        return {
            'roe_3yr': round(roe_3yr, 2),
            'de_current': round(de_current, 2),
            'de_trend': de_trend,
            'fcf_cr': round(fcf_cr, 0),
            'rev_growth_pct': round(rev_growth, 2),
            'op_growth_pct': round(op_growth, 2),
            'margin_trend': margin_trend,
            'data_completeness': 'FULL',
            'manual_review': None
        }

    except Exception as e:
        return {
            'roe_3yr': None, 'de_current': None, 'de_trend': None,
            'fcf_cr': None, 'rev_growth_pct': None, 'op_growth_pct': None,
            'margin_trend': None, 'data_completeness': 'PARTIAL',
            'manual_review': None
        }

def run_fundamental_filter(df):
    """Filter stocks using ROE, D/E, FCF, revenue and operating profit growth."""
    strict_pass = []
    borderline_pass = []

    for _, row in df.iterrows():
        ticker = row['ticker']
        sector = row['sector']

        # Financial services — skip hard filters, route to borderline
        if sector in FINANCIAL_SECTORS:
            result = row.copy()
            result['quality_tag'] = 'BORDERLINE_PASS'
            result['relaxed_criteria'] = None
            result['manual_review'] = 'FINANCIAL SERVICES — sector metrics unavailable'
            result['data_completeness'] = 'PARTIAL'
            result['roe_3yr'] = None
            result['de_current'] = None
            result['de_trend'] = None
            result['fcf_cr'] = None
            result['rev_growth_pct'] = None
            result['op_growth_pct'] = None
            result['margin_trend'] = None
            borderline_pass.append(result)
            continue

        # Fetch fundamentals
        metrics = _get_fundamentals(ticker)

        # If all data missing — route to borderline with partial flag
        if metrics['data_completeness'] == 'PARTIAL' and metrics['roe_3yr'] is None:
            result = row.copy()
            for key, value in metrics.items():
                result[key] = value
            result['quality_tag'] = 'PARTIAL'
            result['relaxed_criteria'] = None
            borderline_pass.append(result)
            continue

        # Sector specific D/E threshold
        de_threshold = DE_MAX_CAPEX_HEAVY if sector in CAPEX_HEAVY_SECTORS else DE_MAX_DEFAULT

        # Score each criteria
        pass_roe = metrics['roe_3yr'] is not None and metrics['roe_3yr'] > ROE_MIN_STRICT
        pass_de = metrics['de_current'] is not None and metrics['de_current'] < de_threshold
        pass_fcf = metrics['fcf_cr'] is not None and metrics['fcf_cr'] > 0
        pass_rev = metrics['rev_growth_pct'] is not None and metrics['rev_growth_pct'] > 5
        pass_op = metrics['op_growth_pct'] is not None and metrics['op_growth_pct'] > 0

        score = sum([pass_roe, pass_de, pass_fcf, pass_rev, pass_op])

        result = row.copy()
        for key, value in metrics.items():
            result[key] = value

        # Strict pass — all 5
        if score == FUNDAMENTAL_MIN_STRICT:
            result['quality_tag'] = 'STRICT_PASS'
            result['relaxed_criteria'] = None
            strict_pass.append(result)

        # Borderline pass — 4 of 5
        elif score >= FUNDAMENTAL_MIN_BORDERLINE:
            failed = []
            if not pass_roe: failed.append(f"ROE={metrics['roe_3yr']:.1f}%")
            if not pass_de: failed.append(f"D/E={metrics['de_current']:.2f}")
            if not pass_fcf: failed.append(f"FCF={metrics['fcf_cr']:.0f}Cr")
            if not pass_rev: failed.append(f"RevGrowth={metrics['rev_growth_pct']:.1f}%")
            if not pass_op: failed.append(f"OpGrowth={metrics['op_growth_pct']:.1f}%")
            result['quality_tag'] = 'BORDERLINE_PASS'
            result['relaxed_criteria'] = ', '.join(failed)
            borderline_pass.append(result)

        # Rejected
        else:
            continue

    df_strict = pd.DataFrame(strict_pass).reset_index(drop=True)
    df_borderline = pd.DataFrame(borderline_pass).reset_index(drop=True)

    print(f"{len(df_strict)} stocks — STRICT PASS")
    print(f"{len(df_borderline)} stocks — BORDERLINE PASS")

    return df_strict, df_borderline