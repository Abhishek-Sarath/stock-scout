# module2_enricher.py
# Purpose: Enrich shortlisted stocks with contextual data for LLM brief generation
#
# Steps:
# 1. Analyst consensus and target price (yfinance)
# 2. News headlines (NewsAPI)
# 3. Price levels — Fibonacci, entry zone, stop loss (calculated)
# 4. Relative strength vs Nifty 500 (calculated)
# 5. Earnings calendar (yfinance)
# 6. Accounting flags — CCC trend, PAT vs CFO, receivables (calculated)
import yfinance as yf
import os
from dotenv import load_dotenv
import pandas as pd
import feedparser
from urllib.parse import quote

load_dotenv()

NEWS_API_KEY = os.getenv('NEWS_API_KEY')

def get_analyst_data(ticker):
    """Fetch analyst consensus and price targets from yfinance."""
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        info = stock.info

        current_price = info.get('currentPrice')
        target_mean = info.get('targetMeanPrice')
        target_high = info.get('targetHighPrice')
        target_low = info.get('targetLowPrice')
        num_analysts = info.get('numberOfAnalystOpinions')

        raw_recommendation = info.get('recommendationKey', 'N/A')
        # yfinance sometimes returns the literal string "none" when there's
        # genuinely no analyst recommendation on file — this is different
        # from the key being absent entirely. Without this check, "none"
        # gets title-cased into "None", which looks identical to Python's
        # None when printed but isn't caught by any `is None` check
        # downstream, silently producing "Consensus: None" in the brief
        # even when other analyst fields (count, target) are populated.
        if raw_recommendation is None or raw_recommendation.lower() == 'none':
            recommendation = None
        else:
            recommendation = raw_recommendation.replace('_', ' ').title()

        implied_upside = None
        if current_price and target_mean:
            implied_upside = round((target_mean - current_price) / current_price * 100, 1)

        return {
            'analyst_consensus': recommendation,
            'analyst_count': num_analysts,
            'target_mean': target_mean,
            'target_high': target_high,
            'target_low': target_low,
            'current_price': current_price,
            'implied_upside_pct': implied_upside
        }

    except Exception:
        return {
            'analyst_consensus': None,
            'analyst_count': None,
            'target_mean': None,
            'target_high': None,
            'target_low': None,
            'current_price': None,
            'implied_upside_pct': None
        }
import requests


import json
import os
from datetime import datetime, timedelta

def _is_relevant(headline_text, company_name):
    """
    Basic relevance check: does the headline actually mention the
    company? Without this, broad news searches can pull in loosely
    related but genuinely unrelated articles (e.g. a different
    company in the same industry, or a name that partially matches).
    """
    # Use just the first word of the company name for matching, since
    # official names often carry suffixes (Ltd, Limited) that won't
    # appear in casual headline phrasing.
    key_term = company_name.split()[0].lower()
    return key_term in headline_text.lower()


def _fetch_google_news_rss(company_name, ticker):
    """
    Primary news source: Google News RSS, scoped to Indian financial
    press via hl/gl/ceid params, restricted to last 7 days via when:7d.
    Filters results through _is_relevant() before accepting, since
    Google's search-based matching can surface loosely related but
    genuinely unrelated articles.
    Returns a list of headline dicts, or [] if nothing found/parseable.
    """
    query = quote(f"{company_name} when:7d")
    url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"

    try:
        feed = feedparser.parse(url)
        headlines = []
        for entry in feed.entries[:10]:  # pull a few extra since some will be filtered out
            title = entry.get('title', '')
            if ' - ' in title:
                headline_text, source = title.rsplit(' - ', 1)
            else:
                headline_text, source = title, 'Unknown source'

            if not _is_relevant(headline_text, company_name):
                continue

            published = entry.get('published', '')
            date_str = published[:16] if published else 'date unknown'

            headlines.append({
                'headline': headline_text.strip(),
                'source': source.strip(),
                'date': date_str
            })

            if len(headlines) == 5:
                break

        return headlines
    except Exception as e:
        print(f"WARNING: Google News RSS fetch failed for {ticker} — {e}")
        return []


def _fetch_yfinance_news(ticker, company_name):
    """
    Fallback news source: yfinance's own ticker-associated news feed.
    Ticker-based rather than keyword-based, so structurally less prone
    to false matches than a text search — but still filtered through
    _is_relevant() for consistency and defense-in-depth.
    """
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        raw_news = stock.news
        headlines = []
        for item in raw_news[:10]:
            content = item.get('content', item)
            title = content.get('title', 'Untitled')

            if not _is_relevant(title, company_name):
                continue

            source = content.get('provider', {}).get('displayName', 'Unknown source') \
                if isinstance(content.get('provider'), dict) else 'Unknown source'
            pub_date = content.get('pubDate', '')[:10] if content.get('pubDate') else 'date unknown'

            headlines.append({
                'headline': title,
                'source': source,
                'date': pub_date
            })

            if len(headlines) == 5:
                break

        return headlines
    except Exception as e:
        print(f"WARNING: yfinance news fetch failed for {ticker} — {e}")
        return []


def get_news_headlines(company_name, ticker):
    """
    Fetch last 7 days of news headlines for a stock.

    Tries Google News RSS first (India-scoped, better coverage of
    Indian mid/small-caps than global news APIs), falls back to
    yfinance's ticker-based news feed if RSS returns nothing.
    Both sources are filtered for relevance before being accepted.

    Caches combined result for 24 hours per ticker.
    """
    cache_path = 'data/cache/news_cache.json'

    try:
        with open(cache_path, 'r') as f:
            cache = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        cache = {}

    if ticker in cache:
        cached_time = datetime.fromisoformat(cache[ticker]['timestamp'])
        if datetime.now() - cached_time < timedelta(hours=24):
            return cache[ticker]['headlines']

    headlines = _fetch_google_news_rss(company_name, ticker)

    if not headlines:
        headlines = _fetch_yfinance_news(ticker, company_name)

    cache[ticker] = {
        'timestamp': datetime.now().isoformat(),
        'headlines': headlines
    }
    try:
        with open(cache_path, 'w') as f:
            json.dump(cache, f, indent=2)
    except Exception as e:
        print(f"WARNING: Could not write news cache for {ticker} — {e}")

    return headlines

def get_price_levels(ticker):
    """Calculate key price levels, Fibonacci, volume analysis and support zones."""
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        hist_max = stock.history(period='max')
        hist_2y = stock.history(period='2y')
        close_max = hist_max['Close']
        close = hist_2y['Close']
        volume = hist_2y['Volume']

        ath = round(float(close_max.max()), 2)
        week52_high = round(float(close.tail(252).max()), 2)
        week52_low = round(float(close.tail(252).min()), 2)
        current = round(float(close.iloc[-1]), 2)

        # 200 DMA and 50 DMA
        dma_200 = round(float(close.rolling(200).mean().iloc[-1]), 2)
        dma_50 = round(float(close.rolling(50).mean().iloc[-1]), 2)
        dma_slope = float(close.rolling(200).mean().iloc[-1] - close.rolling(200).mean().iloc[-20])
        dma_slope_direction = 'positive' if dma_slope > 0 else 'negative'

        # Fibonacci retracements from ATH to 52W low
        diff = ath - week52_low
        fib_382 = round(ath - diff * 0.382, 2)
        fib_500 = round(ath - diff * 0.500, 2)
        fib_618 = round(ath - diff * 0.618, 2)

        # Nearest Fibonacci level
        fib_levels = {'fib_382': fib_382, 'fib_500': fib_500, 'fib_618': fib_618}
        nearest_fib = min(fib_levels, key=lambda k: abs(fib_levels[k] - current))
        nearest_fib_price = fib_levels[nearest_fib]

        # Round number support
        round_support = float((current // 50) * 50)
        round_resistance = round_support + 50

        # Entry zone — within 2% of nearest Fibonacci support
        entry_low = round(nearest_fib_price * 0.98, 2)
        entry_high = round(nearest_fib_price * 1.02, 2)

        # Stop loss — 7% below entry low or just below 52W low
        stop_loss = round(max(entry_low * 0.93, week52_low * 0.97), 2)

        # Volume analysis
        avg_volume_30d = float(volume.tail(30).mean())
        avg_volume_20d = float(volume.tail(20).mean())
        volume_trend = 'RISING' if avg_volume_20d > avg_volume_30d else 'FALLING'

        # Volume spike — any day in last 30 days with 2x average volume
        recent_volume = volume.tail(30)
        volume_spike = bool((recent_volume > avg_volume_30d * 2).any())
        spike_dates = recent_volume[recent_volume > avg_volume_30d * 2].index.strftime('%Y-%m-%d').tolist()

        return {
            'ath': ath,
            'week52_high': week52_high,
            'week52_low': week52_low,
            'current_price': current,
            'dma_200': dma_200,
            'dma_50': dma_50,
            'dma_slope': dma_slope_direction,
            'fib_382': fib_382,
            'fib_500': fib_500,
            'fib_618': fib_618,
            'nearest_fib': nearest_fib,
            'round_support': round_support,
            'round_resistance': round_resistance,
            'entry_zone_low': entry_low,
            'entry_zone_high': entry_high,
            'stop_loss': stop_loss,
            'volume_trend': volume_trend,
            'volume_spike': volume_spike,
            'volume_spike_dates': spike_dates
        }

    except Exception:
        return None





def get_relative_strength(ticker, sector, index_data):
    """Calculate stock returns vs Nifty 500 and sector index over 1M, 3M, 6M.
    Uses pre-fetched index_data from get_index_data() to avoid redundant downloads."""
    try:
        from datetime import datetime, timedelta
        end = datetime.today()
        start = end - timedelta(days=365)

        SECTOR_INDEX_MAP = {
            'Metals & Mining': 'metal',
            'Automobile and Auto Components': 'auto',
            'Healthcare': 'pharma',
            'Information Technology': 'it',
            'Fast Moving Consumer Goods': 'fmcg',
            'Financial Services': 'bank',
            'Power': 'energy',
            'Oil Gas & Consumable Fuels': 'energy',
            'Consumer Durables': 'consumption',
            'Capital Goods': 'infra',
            'Construction': 'infra',
            'Realty': 'realty',
        }

        sector_key = SECTOR_INDEX_MAP.get(sector, None)

        # Only fetch individual stock data — index data comes pre-fetched
        stock_hist = yf.download(f"{ticker}.NS", start=start, end=end, progress=False)['Close'].squeeze()
        nifty_hist = index_data.get('nifty500')
        sector_hist = index_data.get(sector_key) if sector_key else None

        def pct_return(series, days):
            if series is None or len(series) < days:
                return None
            return round(float((series.iloc[-1] - series.iloc[-days]) / series.iloc[-days] * 100), 1)

        def diff(a, b):
            if a is None or b is None:
                return None
            return round(a - b, 1)

        stock_1m = pct_return(stock_hist, 21)
        stock_3m = pct_return(stock_hist, 63)
        stock_6m = pct_return(stock_hist, 126)
        nifty_1m = pct_return(nifty_hist, 21)
        nifty_3m = pct_return(nifty_hist, 63)
        nifty_6m = pct_return(nifty_hist, 126)
        sector_1m = pct_return(sector_hist, 21)
        sector_3m = pct_return(sector_hist, 63)
        sector_6m = pct_return(sector_hist, 126)

        return {
            'stock_1m': stock_1m,
            'stock_3m': stock_3m,
            'stock_6m': stock_6m,
            'nifty500_1m': nifty_1m,
            'nifty500_3m': nifty_3m,
            'nifty500_6m': nifty_6m,
            'sector_index': sector_key,
            'sector_1m': sector_1m,
            'sector_3m': sector_3m,
            'sector_6m': sector_6m,
            'stock_vs_nifty_1m': diff(stock_1m, nifty_1m),
            'stock_vs_nifty_3m': diff(stock_3m, nifty_3m),
            'stock_vs_nifty_6m': diff(stock_6m, nifty_6m),
            'stock_vs_sector_1m': diff(stock_1m, sector_1m),
            'stock_vs_sector_3m': diff(stock_3m, sector_3m),
            'stock_vs_sector_6m': diff(stock_6m, sector_6m),
            'sector_vs_nifty_1m': diff(sector_1m, nifty_1m),
            'sector_vs_nifty_3m': diff(sector_3m, nifty_3m),
            'sector_vs_nifty_6m': diff(sector_6m, nifty_6m),
        }

    except Exception:
        return None

def get_earnings_calendar(ticker):
    """
    Fetch the next earnings date for a stock and flag if it's imminent.

    earnings_warning  = True if earnings are within 14 days
    earnings_imminent = True if earnings are within 7 days
    """
    from datetime import datetime

    try:
        stock = yf.Ticker(f"{ticker}.NS")
        calendar = stock.calendar

        earnings_date = None
        if calendar and 'Earnings Date' in calendar:
            dates = calendar['Earnings Date']
            # yfinance sometimes returns a list of possible dates (a range)
            # rather than a single confirmed date — take the earliest one
            if isinstance(dates, list) and len(dates) > 0:
                earnings_date = dates[0]
            elif dates:
                earnings_date = dates

        if earnings_date is None:
            return {
                'next_earnings_date': None,
                'days_until_earnings': None,
                'earnings_warning': False,
                'earnings_imminent': False,
                'data_completeness': 'PARTIAL'
            }

        today = datetime.today().date()
        days_until = (earnings_date - today).days

        # A negative days_until means yfinance returned a past date —
        # not the "next" earnings date as expected. Don't trust it as
        # a forward-looking signal in that case.
        if days_until < 0:
            return {
                'next_earnings_date': earnings_date.isoformat(),
                'days_until_earnings': days_until,
                'earnings_warning': False,
                'earnings_imminent': False,
                'data_completeness': 'PARTIAL'
            }

        return {
            'next_earnings_date': earnings_date.isoformat(),
            'days_until_earnings': days_until,
            'earnings_warning': days_until <= 14,
            'earnings_imminent': days_until <= 7,
            'data_completeness': 'FULL'
        }

    except Exception as e:
        print(f"WARNING: get_earnings_calendar failed for {ticker} — {e}")
        return {
            'next_earnings_date': None,
            'days_until_earnings': None,
            'earnings_warning': False,
            'earnings_imminent': False,
            'data_completeness': 'PARTIAL'
        }

def get_accounting_flags(ticker):
    """
    Detect accounting red flags for one stock:
    - Receivables growing faster than revenue (>15pp gap)
    - PAT vs CFO divergence (profit up >20%, cash flow flat/negative)
    - Cash Conversion Cycle (CCC) trend over 3 years

    Flags are warnings, not disqualifiers — surfaced in the brief
    for human review, never used to silently reject a stock.
    """
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        fin = stock.financials
        bs = stock.balance_sheet

        flags = {
            'receivables_growth_flag': False,
            'receivables_note': None,
            'pat_cfo_divergence': False,
            'pat_cfo_note': None,
            'ccc_trend': None,
            'ccc_values': None,
            'data_completeness': 'FULL'
        }

        missing_fields = []

        # ── Check 1: Receivables vs Revenue ──────────────────────
        try:
            receivables = bs.loc['Accounts Receivable'].iloc[:2]
            revenue = fin.loc['Total Revenue'].iloc[:2]

            rev_prior = revenue.iloc[1]
            recv_prior = receivables.iloc[1]

            if rev_prior == 0 or recv_prior == 0:
                missing_fields.append('receivables_growth (zero base year)')
            else:
                rev_growth = (revenue.iloc[0] - rev_prior) / rev_prior * 100
                recv_growth = (receivables.iloc[0] - recv_prior) / recv_prior * 100
                gap = recv_growth - rev_growth

                flags['receivables_growth_flag'] = bool(gap > 15)
                flags['receivables_note'] = (
                    f"Receivables grew {recv_growth:.1f}% vs revenue growth "
                    f"{rev_growth:.1f}% — gap of {gap:.1f}pp"
                )
        except (KeyError, IndexError):
            missing_fields.append('receivables_growth')

        # ── Check 2: PAT vs CFO divergence ───────────────────────
        try:
            cf = stock.cashflow
            net_income = fin.loc['Net Income'].iloc[:2]
            cfo = cf.loc['Operating Cash Flow'].iloc[:2]

            ni_prior = net_income.iloc[1]
            if ni_prior == 0:
                missing_fields.append('pat_cfo_divergence (zero base year)')
            else:
                pat_growth = (net_income.iloc[0] - ni_prior) / ni_prior * 100
                cfo_current = cfo.iloc[0]
                cfo_prior = cfo.iloc[1]
                cfo_flat_or_negative = cfo_current <= cfo_prior or cfo_current <= 0

                flags['pat_cfo_divergence'] = bool(pat_growth > 20 and cfo_flat_or_negative)
                flags['pat_cfo_note'] = (
                    f"PAT grew {pat_growth:.1f}% YoY, CFO went from "
                    f"₹{cfo_prior/1e7:.0f}Cr to ₹{cfo_current/1e7:.0f}Cr"
                )
        except (KeyError, IndexError):
            missing_fields.append('pat_cfo_divergence')

        # ── Check 3: Cash Conversion Cycle trend (3yr) ───────────
        try:
            receivables_3yr = bs.loc['Accounts Receivable'].iloc[:3]
            inventory_3yr = bs.loc['Inventory'].iloc[:3]
            payables_3yr = bs.loc['Payables'].iloc[:3]
            cogs_3yr = fin.loc['Cost Of Revenue'].iloc[:3]
            revenue_3yr = fin.loc['Total Revenue'].iloc[:3]

            ccc_values = []
            for i in range(3):
                cogs_i = cogs_3yr.iloc[i]
                if cogs_i == 0 or pd.isna(cogs_i):
                    ccc_values.append(None)
                    continue

                recv_days = (receivables_3yr.iloc[i] / revenue_3yr.iloc[i]) * 365
                inv_days = (inventory_3yr.iloc[i] / cogs_i) * 365
                pay_days = (payables_3yr.iloc[i] / cogs_i) * 365
                ccc = recv_days + inv_days - pay_days
                ccc_values.append(round(float(ccc), 1))

            if ccc_values[0] is not None and ccc_values[1] is not None:
                if ccc_values[0] < ccc_values[1]:
                    ccc_trend = 'IMPROVING'
                elif ccc_values[0] > ccc_values[1]:
                    ccc_trend = 'DETERIORATING'
                else:
                    ccc_trend = 'STABLE'
                flags['ccc_trend'] = ccc_trend
                flags['ccc_values'] = ccc_values
            else:
                missing_fields.append('ccc_trend (unusable COGS/revenue in recent years)')

        except (KeyError, IndexError):
            missing_fields.append('ccc_trend')

        if missing_fields:
            flags['data_completeness'] = 'PARTIAL'
            flags['missing_fields'] = missing_fields
        else:
            flags['missing_fields'] = []

        return flags

    except Exception as e:
        print(f"WARNING: get_accounting_flags failed for {ticker} — {e}")
        return {
            'receivables_growth_flag': False, 'receivables_note': None,
            'pat_cfo_divergence': False, 'pat_cfo_note': None,
            'ccc_trend': None, 'ccc_values': None,
            'data_completeness': 'PARTIAL', 'missing_fields': ['all — fetch failed']
        }
def enrich_stock(row, index_data):
    """
    Master enrichment function — combines all module2 data sources into
    one dictionary for a single stock.

    Parameters:
        row        — a row from df_strict or df_borderline (pandas Series),
                     must contain at minimum: ticker, company_name, sector
        index_data — pre-fetched Nifty 500 + sector index data from
                     module0.get_index_data(), reused across all stocks

    Each underlying function already handles its own failures gracefully
    (returns None/PARTIAL rather than raising) — this function's job is
    just to assemble those results, not to add new error handling on top.
    """
    ticker = row['ticker']
    company_name = row['company_name']
    sector = row['sector']

    analyst_data = get_analyst_data(ticker)
    news_headlines = get_news_headlines(company_name, ticker)
    price_levels = get_price_levels(ticker)
    relative_strength = get_relative_strength(ticker, sector, index_data)
    earnings_calendar = get_earnings_calendar(ticker)
    accounting_flags = get_accounting_flags(ticker)

    # Track which sections came back unusable, so downstream code
    # (Module 3, Streamlit) can flag data gaps without re-deriving this
    missing_sections = []
    if price_levels is None:
        missing_sections.append('price_levels')
    if relative_strength is None:
        missing_sections.append('relative_strength')

    enriched = {
        'ticker': ticker,
        'company_name': company_name,
        'sector': sector,

        # From Stage 1/2 screening (already present on the row)
        'quality_tag': row.get('quality_tag'),
        'signal_tag': row.get('tag'),
        'swing_score': row.get('swing_score'),
        'lt_score': row.get('lt_score'),

        # Module 2 enrichment
        'analyst_data': analyst_data,
        'news_headlines': news_headlines,
        'price_levels': price_levels,
        'relative_strength': relative_strength,
        'earnings_calendar': earnings_calendar,
        'accounting_flags': accounting_flags,

        'missing_sections': missing_sections,
        'data_completeness': 'PARTIAL' if missing_sections else 'FULL',
    }

    return enriched