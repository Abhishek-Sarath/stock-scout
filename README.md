# Stock Scout V1

An automated Python-based stock screening system that scans the Nifty 500 daily 
and identifies high-quality stocks at temporary price dislocations.

## Tech Stack

- **Data**: yfinance (price data and fundamentals)
- **LLM**: Gemini 3.1 Flash-Lite (free tier)
- **UI**: Streamlit
- **Automation**: GitHub Actions
- **Language**: Python 3.11


## V1 Scoping Decisions (Design Doc Deviations)

- **Promoter Pledging dropped from Stage 2 fundamental criteria.**
  Not reliably available from yfinance or FMP free tier. Substituted
  with Operating Profit Growth YoY as a meaningful proxy for
  business quality. Deliberate V1 scoping decision — design doc
  Section 8 fundamental criteria table is superseded by this.
  V2 upgrade path: reintroduce pledging via paid data source
  (e.g. Screener.in premium), alongside the Banking/Insurance
  sector upgrade already planned.