# Two Pockets

A currency converter website for Phnom Penh, written in Python with Flask.

People in Cambodia carry two currencies: US dollars in one pocket and riel in the other. Prices can be in either, people pay with a mix, and shops give change in dollars plus riel at their own round rate (often 4,000 riel to the dollar). Two Pockets does two jobs:

1. Converts between about 160 currencies using live mid-market rates.
2. Prices gold the way Cambodian gold shops weigh it: by the chi (3.75 g), damlung (37.5 g) and hun, as well as grams and troy ounces, in dollars and riel, for 24K, 22K, 18K or 14K gold.
3. Works out the change a shop owes you, in real dollar and riel notes, rounded to 100 riel the way shops round it, and shows how much the shop's rate costs you compared with the market rate.

## Run it

You need Python 3.10 or newer.

```bash
cd two-pockets
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8000 in your browser. (The site uses port 8000 because macOS uses port 5000 for AirPlay, which shows an "Access denied, HTTP 403" page.)

Run the tests:

```bash
python -m pytest -v
```

## Open it in PyCharm

1. File > Open, and pick the `two-pockets` folder.
2. When PyCharm offers to create a virtual environment from `requirements.txt`, accept. Otherwise go to Settings > Project > Python Interpreter > Add Interpreter > Virtualenv, then open `requirements.txt` and click "Install requirements".
3. Pick "Run site" from the run menu at the top right and press the green play button. Open http://127.0.0.1:8000.
4. Pick "Run tests" to run the whole test suite.

## Where the rates come from

The site tries these in order and always tells you which one it used:

| Order | Source | When it's used |
|---|---|---|
| 1 | [ExchangeRate-API open access](https://www.exchangerate-api.com/docs/free) (`open.er-api.com`) | Normally. Free, no API key, updated daily. |
| 2 | [fawazahmed0/exchange-api](https://github.com/fawazahmed0/exchange-api) on jsDelivr | If source 1 is down. |
| 3 | Last saved rates in the SQLite database | If you are offline. The page says how old they are. |
| 4 | `twopockets/snapshot_rates.json` | First run with no internet. Approximate rates from November 2026. |

Gold uses the same idea: the gold price (code XAU) from the rate table if it has one, then fawazahmed0/exchange-api (which lists metals), then [xaus.com](https://xaus.com/api) (free, no key), then the last saved price, then a built-in price from 11 Nov 2026. Gold is also in the converter as "XAU", one troy ounce.

Downloaded rates are reused for one hour, so the site doesn't call the API on every click. If every live source fails, it waits five minutes before trying again, so an offline laptop stays fast.

## How it stays accurate

- All money is `decimal.Decimal`, never `float`. Floats can't store most decimal fractions exactly.
- JSON from the APIs is parsed with `parse_float=Decimal`, so the exact digits the API sent are kept.
- Cross rates (for example EUR to KHR) are computed as (USD to KHR) / (USD to EUR), and rounding happens only once, at the end.
- Each currency is rounded the way it is normally written: cents for dollars, whole units for riel, yen, dong and kip.
- Responses from the APIs are validated: the base must be exactly 1 USD, rates must be positive, and non-currencies (gold, crypto) are dropped.

## Project structure

```
two-pockets/
├── app.py                     start the site
├── requirements.txt
├── twopockets/
│   ├── currencies.py          names, symbols, decimal places
│   ├── money.py               parse "1,250.50" safely, format amounts and rates
│   ├── providers.py           RateProvider classes (OOP: abstract base + 3 sources)
│   ├── rate_service.py        caching and fallback between sources
│   ├── storage.py             SQLite: saved rates and conversion history
│   ├── converter.py           Decimal conversion
│   ├── change.py              mixed dollar and riel change, note breakdown
│   ├── gold.py                gold price by chi, damlung, gram, ounce and purity
│   ├── web.py                 Flask routes, HTML fragments, JSON API
│   ├── snapshot_rates.json    built-in backup rates
│   ├── templates/             Jinja2 HTML
│   └── static/                CSS, a little JavaScript, favicon
├── tests/                     pytest suite (82 tests, no internet needed)
└── docs/bug_log.md            bugs found and how they were fixed
```

Course concepts used: classes and inheritance (`RateProvider` and its subclasses), dataclasses, dictionaries and lists, file handling (JSON), a database (SQLite), error handling with custom exceptions, an external API, logging, and a web interface.

## JSON API

| Endpoint | Example |
|---|---|
| `GET /api/rates` | all rates against USD, plus source and time |
| `GET /api/convert` | `/api/convert?amount=100&from=USD&to=KHR` |
| `GET /api/gold` | `/api/gold?weight=1&unit=damlung&purity=24k` |
| `GET /api/change` | `/api/change?price=7.35&price_currency=USD&paid_usd=10&paid_khr=0&shop_rate=4000&mode=mixed` |

## Works without JavaScript

Both forms submit to the server and the page renders the result. With JavaScript on, results update as you type, but the browser still asks Python for the answer. No maths is done in JavaScript.

## Put it online (Render, free)

1. Push this folder to a GitHub repository.
2. On [render.com](https://render.com), create a new Web Service from that repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app`
5. Deploy. Render gives you a public URL.

On the free plan the database resets when the service restarts. That's fine: the site downloads fresh rates again.

## GenAI usage

Fill this in honestly for your submission: which AI tools you used, what for, and which prompts. The rubric deducts 5% if it's missing.

## Credits

Rates by [Exchange Rate API](https://www.exchangerate-api.com). Backup rates from [exchange-api](https://github.com/fawazahmed0/exchange-api). Fonts: Fraunces, Public Sans and Noto Sans Khmer from Google Fonts.
