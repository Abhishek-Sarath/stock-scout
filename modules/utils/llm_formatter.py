# llm_formatter.py
# Purpose: Convert enriched stock dictionaries into clean markdown strings
# for the LLM brief generator (module3_brief.py). Built section-by-section,
# one function per data source, matching enrich_stock()'s output structure.


def format_analyst_section(analyst_data):
    """
    Convert analyst data dict into a markdown section.
    Handles missing/None fields explicitly rather than crashing or
    silently printing 'None' into the brief. Shows partial data
    (e.g. target/upside without a consensus rating) rather than
    hiding everything if only one field is missing.
    """
    if analyst_data is None or (
        analyst_data.get('analyst_consensus') is None
        and analyst_data.get('analyst_count') is None
        and analyst_data.get('target_mean') is None
    ):
        return "## Analyst View\nNo analyst coverage data available.\n"

    consensus = analyst_data.get('analyst_consensus') or 'No rating available'
    count = analyst_data.get('analyst_count')
    target_mean = analyst_data.get('target_mean')
    implied_upside = analyst_data.get('implied_upside_pct')

    count_str = f"{count} analysts" if count is not None else "analyst count unavailable"
    target_str = f"₹{target_mean:.1f}" if target_mean is not None else "N/A"
    upside_str = f"{implied_upside:+.1f}%" if implied_upside is not None else "N/A"

    return (
        f"## Analyst View\n"
        f"Consensus: {consensus} ({count_str}) | "
        f"Target: {target_str} | "
        f"Implied Upside: {upside_str}\n"
    )
import math


def _is_missing(value):
    """True if value is None or NaN — both mean 'no usable number here.'"""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def format_price_levels_section(price_levels):
    """
    Convert price_levels dict into a markdown section.
    get_price_levels() can return None entirely (e.g. yfinance fetch failed) —
    handle that explicitly rather than crashing on a None.get() call.
    Also guards against individual fields being NaN (e.g. insufficient
    history for a 200 DMA), which is not the same as None and would
    otherwise print '₹nan' straight into the brief.
    """
    if price_levels is None:
        return "## Key Price Levels\nPrice level data unavailable.\n"

    ath = price_levels.get('ath')
    week52_high = price_levels.get('week52_high')
    week52_low = price_levels.get('week52_low')
    dma_200 = price_levels.get('dma_200')
    dma_slope = price_levels.get('dma_slope', 'unknown')
    fib_382 = price_levels.get('fib_382')
    fib_500 = price_levels.get('fib_500')
    fib_618 = price_levels.get('fib_618')
    nearest_fib = price_levels.get('nearest_fib')
    entry_low = price_levels.get('entry_zone_low')
    entry_high = price_levels.get('entry_zone_high')
    stop_loss = price_levels.get('stop_loss')
    volume_trend = price_levels.get('volume_trend', 'unknown')
    volume_spike = price_levels.get('volume_spike', False)
    spike_dates = price_levels.get('volume_spike_dates', [])

    fib_display = {'fib_382': '38.2%', 'fib_500': '50.0%', 'fib_618': '61.8%'}
    nearest_fib_label = fib_display.get(nearest_fib, nearest_fib)
    nearest_fib_price = price_levels.get(nearest_fib) if nearest_fib else None

    lines = ["## Key Price Levels"]
    lines.append(f"- All-Time High: ₹{ath}" if not _is_missing(ath) else "- All-Time High: N/A")
    lines.append(
        f"- 52-Week High: ₹{week52_high} | 52-Week Low: ₹{week52_low}"
        if not _is_missing(week52_high) and not _is_missing(week52_low)
        else "- 52-Week Range: N/A"
    )
    lines.append(
        f"- 200 DMA: ₹{dma_200} (slope: {dma_slope.upper()})"
        if not _is_missing(dma_200)
        else "- 200 DMA: N/A (insufficient price history)"
    )
    lines.append(f"- Fibonacci 38.2%: ₹{fib_382}" if not _is_missing(fib_382) else "- Fibonacci 38.2%: N/A")
    lines.append(f"- Fibonacci 50.0%: ₹{fib_500}" if not _is_missing(fib_500) else "- Fibonacci 50.0%: N/A")
    lines.append(f"- Fibonacci 61.8%: ₹{fib_618}" if not _is_missing(fib_618) else "- Fibonacci 61.8%: N/A")
    lines.append(
        f"- Nearest Support: ₹{nearest_fib_price} ({nearest_fib_label} Fib)"
        if not _is_missing(nearest_fib_price)
        else "- Nearest Support: N/A"
    )
    lines.append(
        f"- Suggested Entry Zone: ₹{entry_low} – ₹{entry_high}"
        if not _is_missing(entry_low) and not _is_missing(entry_high)
        else "- Suggested Entry Zone: N/A"
    )
    lines.append(f"- Suggested Stop Loss: ₹{stop_loss}" if not _is_missing(stop_loss) else "- Suggested Stop Loss: N/A")

    volume_note = f"- Volume Trend: {volume_trend.upper()}"
    if volume_spike:
        dates_str = ', '.join(spike_dates) if spike_dates else 'date unknown'
        volume_note += f" — ⚠️ Volume spike detected ({dates_str})"
    lines.append(volume_note)

    return "\n".join(lines) + "\n"

def format_relative_strength_section(relative_strength):
    """
    Convert relative_strength dict into a markdown table comparing
    stock vs Nifty 500 vs sector index returns.
    get_relative_strength() can return None entirely (e.g. stock download
    failed) — handle that explicitly. Individual period returns can also
    be None (insufficient history for that lookback window) or NaN.
    """
    if relative_strength is None:
        return "## Relative Performance vs Nifty 500\nRelative strength data unavailable.\n"

    def fmt_pct(value):
        if _is_missing(value):
            return "N/A"
        return f"{value:+.1f}%"

    stock_1m = relative_strength.get('stock_1m')
    stock_3m = relative_strength.get('stock_3m')
    stock_6m = relative_strength.get('stock_6m')
    nifty_1m = relative_strength.get('nifty500_1m')
    nifty_3m = relative_strength.get('nifty500_3m')
    nifty_6m = relative_strength.get('nifty500_6m')
    sector_1m = relative_strength.get('sector_1m')
    sector_3m = relative_strength.get('sector_3m')
    sector_6m = relative_strength.get('sector_6m')
    sector_index = relative_strength.get('sector_index')

    lines = ["## Relative Performance vs Nifty 500 and Sector"]

    if sector_index:
        lines.append(f"Sector Index: {sector_index.upper()}\n")
    else:
        lines.append("Sector Index: not available for this sector\n")

    lines.append("| Period | Stock Return | Nifty 500 Return | Sector Return |")
    lines.append("|--------|-------------|-------------------|----------------|")
    lines.append(f"| 1 Month | {fmt_pct(stock_1m)} | {fmt_pct(nifty_1m)} | {fmt_pct(sector_1m)} |")
    lines.append(f"| 3 Month | {fmt_pct(stock_3m)} | {fmt_pct(nifty_3m)} | {fmt_pct(sector_3m)} |")
    lines.append(f"| 6 Month | {fmt_pct(stock_6m)} | {fmt_pct(nifty_6m)} | {fmt_pct(sector_6m)} |")

    return "\n".join(lines) + "\n"


def format_earnings_section(earnings_calendar):
    """
    Convert earnings_calendar dict into a markdown section.
    get_earnings_calendar() always returns a dict (never None), but
    next_earnings_date can be None if yfinance's calendar data was
    unavailable or unusable (see get_earnings_calendar's PARTIAL cases).
    """
    if earnings_calendar is None or earnings_calendar.get('next_earnings_date') is None:
        return "## Earnings\nNext earnings date: not available.\n"

    next_date = earnings_calendar.get('next_earnings_date')
    days_until = earnings_calendar.get('days_until_earnings')
    warning = earnings_calendar.get('earnings_warning', False)
    imminent = earnings_calendar.get('earnings_imminent', False)

    days_str = f"{days_until} days" if not _is_missing(days_until) else "unknown"

    lines = ["## Earnings"]
    lines.append(f"Next Results: {next_date} ({days_str} away)")

    if imminent:
        lines.append("⚠️ EARNINGS IMMINENT — within 7 days. Consider waiting for results before entry.")
    elif warning:
        lines.append("⚠️ Earnings approaching — within 14 days. Near-term volatility likely.")
    else:
        lines.append("No near-term earnings-related volatility expected.")

    return "\n".join(lines) + "\n"

def format_accounting_flags_section(accounting_flags):
    """
    Convert accounting_flags dict into a markdown section.
    get_accounting_flags() always returns a dict (never None).

    Important: CCC trend must never be shown as a bare label. A
    'DETERIORATING' trend on a stock with a deeply negative CCC (e.g.
    -47 -> -19) is very different from the same label on a stock
    going from +5 to +30 days — the label alone would mislead an LLM
    reading this in isolation. Always pair the trend with the actual
    3-year values.
    """
    if accounting_flags is None:
        return "## Accounting Quality Flags\nAccounting flag data unavailable.\n"

    receivables_flag = accounting_flags.get('receivables_growth_flag', False)
    receivables_note = accounting_flags.get('receivables_note')
    pat_cfo_flag = accounting_flags.get('pat_cfo_divergence', False)
    pat_cfo_note = accounting_flags.get('pat_cfo_note')
    ccc_trend = accounting_flags.get('ccc_trend')
    ccc_values = accounting_flags.get('ccc_values')
    missing_fields = accounting_flags.get('missing_fields', [])

    lines = ["## Accounting Quality Flags"]

    # Receivables vs Revenue
    if 'receivables_growth' in missing_fields:
        lines.append("- Receivables vs Revenue: data unavailable.")
    elif receivables_flag:
        lines.append(f"- ⚠️ Receivables growing faster than revenue: {receivables_note}")
    else:
        lines.append(f"- ✅ Receivables vs Revenue: no concerning gap detected. {receivables_note}")

    # PAT vs CFO divergence
    if 'pat_cfo_divergence' in missing_fields:
        lines.append("- PAT vs Cash Flow: data unavailable.")
    elif pat_cfo_flag:
        lines.append(f"- ⚠️ PAT vs Cash Flow divergence: {pat_cfo_note}")
    else:
        lines.append(f"- ✅ PAT vs Cash Flow: no divergence detected. {pat_cfo_note}")

    # CCC trend — always show trend + full 3yr values together, never the label alone
    if 'ccc_trend' in missing_fields or ccc_trend is None or ccc_values is None:
        lines.append("- Cash Conversion Cycle: data unavailable.")
    else:
        values_str = ', '.join(f"{v:.1f}" if v is not None else "N/A" for v in ccc_values)
        magnitude_note = ""
        if ccc_values[0] is not None and ccc_values[0] < 0:
            magnitude_note = (
                " Note: CCC remains negative — this indicates the company is "
                "still financed by supplier credit rather than tying up its "
                "own cash, which is generally a position of strength even "
                "when the trend label shows deterioration."
            )
        lines.append(
            f"- Cash Conversion Cycle: {ccc_trend} trend "
            f"(last 3 years, most recent first: {values_str} days).{magnitude_note}"
        )

    return "\n".join(lines) + "\n"


def format_news_section(news_headlines):
    """
    Convert news_headlines list into a markdown section.
    get_news_headlines() returns [] both when genuinely no news was
    found AND when the API call failed — we can't distinguish these
    from the data alone, so the message stays neutral rather than
    claiming 'no news' as a confirmed fact.
    """
    if not news_headlines:
        return "## Recent News (last 7 days)\nNo recent headlines found or news data unavailable.\n"

    lines = ["## Recent News (last 7 days)"]
    for i, item in enumerate(news_headlines, start=1):
        headline = item.get('headline', 'Untitled')
        source = item.get('source', 'Unknown source')
        date = item.get('date', 'date unknown')
        lines.append(f"{i}. [{source}, {date}] {headline}")

    return "\n".join(lines) + "\n"

def format_stock_brief(enriched_stock):
    """
    Master formatter — combines company header + all six section
    formatters into one complete markdown document, ready to send
    to Gemini as the user prompt content.

    Input: the full enriched dict from enrich_stock() (module2_enricher.py).
    """
    ticker = enriched_stock.get('ticker', 'UNKNOWN')
    company_name = enriched_stock.get('company_name', 'Unknown Company')
    sector = enriched_stock.get('sector', 'Unknown Sector')
    quality_tag = enriched_stock.get('quality_tag') or 'UNTAGGED'
    signal_tag = enriched_stock.get('signal_tag') or 'UNTAGGED'
    swing_score = enriched_stock.get('swing_score')
    lt_score = enriched_stock.get('lt_score')

    # Current price and market cap come from price_levels / analyst_data —
    # pull whichever is available rather than duplicating a fetch
    price_levels = enriched_stock.get('price_levels') or {}
    analyst_data = enriched_stock.get('analyst_data') or {}
    current_price = price_levels.get('current_price') or analyst_data.get('current_price')
    price_str = f"₹{current_price}" if current_price is not None else "N/A"

    swing_str = f"{swing_score}/10" if swing_score is not None else "N/A"
    lt_str = f"{lt_score}/10" if lt_score is not None else "N/A"

    header = (
        f"## Company: {company_name} ({ticker})\n"
        f"**Sector:** {sector}\n"
        f"**Current Price:** {price_str}\n"
        f"**Quality Gate:** {quality_tag} | **Signal Tag:** {signal_tag}\n"
        f"**Scores:** Swing {swing_str} | Long Term {lt_str}\n"
    )

    sections = [
        header,
        format_analyst_section(enriched_stock.get('analyst_data')),
        format_news_section(enriched_stock.get('news_headlines')),
        format_relative_strength_section(enriched_stock.get('relative_strength')),
        format_price_levels_section(enriched_stock.get('price_levels')),
        format_earnings_section(enriched_stock.get('earnings_calendar')),
        format_accounting_flags_section(enriched_stock.get('accounting_flags')),
    ]

    # Note any sections that were unavailable, so the LLM prompt itself
    # can be told explicitly not to invent missing data (per your design
    # doc's Incomplete Data Handling Policy)
    missing_sections = enriched_stock.get('missing_sections', [])
    if missing_sections:
        sections.append(
            f"## Data Completeness\n"
            f"⚠️ The following data sections were unavailable for this stock: "
            f"{', '.join(missing_sections)}. Do not invent or estimate values "
            f"for these — explicitly note the gap in your analysis.\n"
        )
    else:
        sections.append("## Data Completeness\nFULL — all sections available.\n")

    return "\n".join(sections)