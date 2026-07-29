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

load_dotenv()

NEWS_API_KEY = os.getenv('NEWS_API_KEY')


def get_analyst_data(ticker):
    """Fetch analyst consensus and price targets from yfinance."""
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        info = stock.info

        current_price = info.get('currentPrice')
        target_mean = info.get('targetMeanPrice')
        recommendation = info.get('recommendationKey', 'N/A').replace('_', ' ').title()
        num_analysts = info.get('numberOfAnalystOpinions')
        target_high = info.get('targetHighPrice')
        target_low = info.get('targetLowPrice')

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

NEWS_CACHE_PATH = "data/cache/news_cache.json"

def _load_news_cache():
    """Load news cache from disk."""
    try:
        with open(NEWS_CACHE_PATH, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _save_news_cache(cache):
    """Save news cache to disk."""
    os.makedirs(os.path.dirname(NEWS_CACHE_PATH), exist_ok=True)
    with open(NEWS_CACHE_PATH, 'w') as f:
        json.dump(cache, f)

def get_news_headlines(company_name, ticker):
    """Fetch last 7 days of news headlines from NewsAPI with 24hr caching."""

    # Validate API key
    if not NEWS_API_KEY:
        print("WARNING: NEWS_API_KEY not loaded from .env")
        return []

    # Check cache
    cache = _load_news_cache()
    cache_key = ticker
    now = datetime.today()

    if cache_key in cache:
        cached_time = datetime.fromisoformat(cache[cache_key]['timestamp'])
        if (now - cached_time).total_seconds() < 86400:  # 24 hours
            return cache[cache_key]['headlines']

    # Fetch from NewsAPI
    try:
        end_date = now.strftime('%Y-%m-%d')
        start_date = (now - timedelta(days=7)).strftime('%Y-%m-%d')

        url = 'https://newsapi.org/v2/everything'
        params = {
            'q': f'"{company_name}" stock OR "{company_name}" shares OR "{company_name}" results',
            'from': start_date,
            'to': end_date,
            'language': 'en',
            'sortBy': 'relevancy',
            'pageSize': 20,
            'apiKey': NEWS_API_KEY
        }

        response = requests.get(url, params=params)
        data = response.json()

        if data.get('status') != 'ok':
            print(f"WARNING: NewsAPI error for {ticker}: {data.get('message', 'unknown error')}")
            return []

        if not data.get('articles'):
            return []

        headlines = []
        for article in data['articles']:
            title = article.get('title', '')
            if company_name.lower() in title.lower():
                headlines.append({
                    'headline': title,
                    'source': article.get('source', {}).get('name'),
                    'date': article.get('publishedAt', '')[:10]
                })
            if len(headlines) == 5:
                break

        # Save to cache
        cache[cache_key] = {
            'timestamp': now.isoformat(),
            'headlines': headlines
        }
        _save_news_cache(cache)

        return headlines

    except Exception as e:
        print(f"WARNING: News fetch failed for {ticker}: {e}")
        return []


def get_price_levels(ticker):
    """Calculate key price levels, Fibonacci, volume analysis and support zones."""
    try:
        stock = yf.Ticker(f"{ticker}.NS")
        hist_max = stock.history(period='max')
        hist_2y = stock.history(period='2y')
        close_max = hist_max['Close']
        close = hist_2y['Close']
        volume = hist_2y['Volume']

        ath = round(close_max.max(), 2)
        week52_high = round(close.tail(252).max(), 2)
        week52_low = round(close.tail(252).min(), 2)
        current = round(close.iloc[-1], 2)

        # 200 DMA and 50 DMA
        dma_200 = round(close.rolling(200).mean().iloc[-1], 2)
        dma_50 = round(close.rolling(50).mean().iloc[-1], 2)
        dma_slope = close.rolling(200).mean().iloc[-1] - close.rolling(200).mean().iloc[-20]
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
        round_support = (current // 50) * 50
        round_resistance = round_support + 50

        # Entry zone — within 2% of nearest Fibonacci support
        entry_low = round(nearest_fib_price * 0.98, 2)
        entry_high = round(nearest_fib_price * 1.02, 2)

        # Stop loss — 7% below entry low or just below 52W low
        stop_loss = round(max(entry_low * 0.93, week52_low * 0.97), 2)

        # Volume analysis
        avg_volume_30d = volume.tail(30).mean()
        avg_volume_20d = volume.tail(20).mean()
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