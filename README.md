# ArthaPulse — Personal NSE/BSE Factual Catalyst, Priced-In & Trend Intelligence

Local-first Indian stock market (NSE/BSE) intelligence dashboard built for **both Intraday and Short-Term Swing (2–15D)** trading using **100% free, zero-login market & exchange data**.

## What It Checks
- **Primary Exchange Filings & PDFs:** NSE Official RSS (`Online_announcements`, `Board_Meetings`, `Corporate_action`), NSE Corporate JSON API, BSE Corporate Announcements API, and automatic `pypdf` extraction of attached filing PDFs.
- **Policy & Financial Wires:** PIB Government Press Releases RSS, Zerodha Pulse, Economic Times, Moneycontrol, Livemint, plus on-demand Google News India RSS for company + sub-industry/product context.
- **Noise Filter & Deduplication:** Drops routine compliance spam (loss of share certificate, trading window closure) and merges duplicate wire articles onto the earliest timestamp.
- **Quantitative "Priced-In?" & Materiality Engine:** Computes deal size vs TTM Revenue %, 5-day pre-news run-up, same-day ATR consumption, VWAP distance, RVOL, 20D/50D SMA alignment, and 20D ADTV liquidity checks.
- **Trend Radar & Second-Order Ripples:** Tracks 7-day sector catalyst velocity, macro/commodity spillovers (Brent Crude, USD/INR, Copper, Gold), PIB policy beneficiaries, and upcoming NSE board meetings.
- **Pluggable AI Engine:** Runs out-of-the-box with zero API keys via the **Deterministic Quant Fact Engine**, or upgrades seamlessly to **Google Gemini 4 (`gemini-4-hydrogen`)** / OpenAI / Ollama from `.env` or the UI Settings modal.

## Quick Start
```powershell
.\start.ps1
```
Then open **http://127.0.0.1:5173** in your browser.
