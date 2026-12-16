# Firsat Bot — Automated Deal Tracker & Telegram Publisher

An open-source Python automation tool powered by Playwright and SQLite that monitors e-commerce product deals, filters false discounts using historical price tracking, and publishes verified deals to Telegram with a live GitHub Pages status dashboard.

## Features
- **Automated Price & Deal Scraping:** Uses headless Chromium via Playwright to extract real-time product prices, discount percentages, and images.
- **Historical Price Validation:** Stores seen products and price history in SQLite (`amazon_hafiza.db`) and JSON (`paylasilan_gecmisi.json`) to prevent duplicate posts and filter fake discounts.
- **Smart Filtering:** Configurable minimum discount thresholds, minimum price filters, and keyword exclusion rules.
- **Live Status Dashboard:** Automatically updates `durum.json` and deploys a static status page (`index.html`) via GitHub Actions & GitHub Pages.

## Configuration
Set the following environment variables (or GitHub Repository Secrets for Actions):

| Variable | Description |
| :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot API token from `@BotFather` |
| `TELEGRAM_CHANNEL_ID` | Target Telegram channel username or chat ID |
| `AMAZON_ASSOCIATE_TAG` | Affiliate tracking tag |
| `MIN_INDIRIM` | Minimum discount percentage threshold (default: `10`) |
| `MIN_FIYAT` | Minimum product price filter (default: `50`) |
| `GORSEL_ZORUNLU` | Require product image before publishing (`0` or `1`) |

## Local Usage
```bash
pip install playwright requests
playwright install chromium
python kampanya_bot.py
