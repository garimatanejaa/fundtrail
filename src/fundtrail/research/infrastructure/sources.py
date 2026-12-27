"""Public price sources: AMFI and mfapi.in for funds, Yahoo for stocks, niftyindices for members."""
import csv
import io
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import quote

import httpx

AMFI_URL = "https://www.amfiindia.com/spages/NAVAll.txt"
NAV_URL = "https://api.mfapi.in/mf"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
INDEX_URL = "https://niftyindices.com/IndexConstituent"
HEADERS = {"User-Agent": "Mozilla/5.0"}
CATEGORY_LINE = re.compile(r"^(?:Open Ended|Close Ended|Interval)[^(]*\((.*)\)\s*$")


@dataclass(frozen=True)
class Scheme:
    code: str
    name: str
    plan: str
    option: str
    category: str
    nav_date: str


def _get(url: str, **params) -> httpx.Response:
    response = httpx.get(url, params=params or None, headers=HEADERS, timeout=60,
                         follow_redirects=True)
    response.raise_for_status()
    return response


def _category(header: str) -> str:
    """"Equity Scheme - Flexi Cap Fund" and "Equity Schemes - Flexi Cap Fund" are one category."""
    return re.sub(r"\s+Fund$", "", header.split(" - ", 1)[-1].strip())


def parse_amfi(text: str) -> list[Scheme]:
    schemes, category = [], ""
    for line in text.splitlines():
        if header := CATEGORY_LINE.match(line.strip()):
            category = _category(header.group(1))
            continue
        cells = line.split(";")
        if len(cells) == 8 and cells[0].isdigit():
            schemes.append(Scheme(cells[0], cells[3].strip(), cells[4].strip(), cells[5].strip(),
                                  category, cells[7].strip()))
    return schemes


def fetch_amfi() -> str:
    return _get(AMFI_URL).text


def fetch_navs(code: str) -> dict[str, float]:
    rows = _get(f"{NAV_URL}/{int(code)}").json()["data"]
    return {datetime.strptime(r["date"], "%d-%m-%Y").date().isoformat(): float(r["nav"])
            for r in rows}


def ticker_symbol(ticker: str) -> str:
    symbol = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9&\-]{0,19}(\.(NS|BO))?", symbol):
        raise ValueError(f"not a stock ticker: {ticker}")
    return symbol if symbol.endswith((".NS", ".BO")) else f"{symbol}.NS"


def parse_yahoo(body: dict) -> tuple[str, dict[date, float]]:
    result = body["chart"]["result"]
    if not result:
        raise ValueError("no data for this ticker")
    closes = result[0]["indicators"]["adjclose"][0]["adjclose"]  # adjusted for splits and dividends
    prices = {datetime.fromtimestamp(t, UTC).date(): c
              for t, c in zip(result[0]["timestamp"], closes) if c}
    return result[0]["meta"].get("longName", ""), prices


def fetch_stock(symbol: str) -> dict:
    try:
        name, prices = parse_yahoo(_get(f"{YAHOO_URL}/{quote(symbol)}", range="10y",
                                        interval="1d").json())
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 404:
            raise ValueError("no data for this ticker") from None
        raise
    return {"name": name, "prices": {d.isoformat(): p for d, p in prices.items()}}


def index_url(name: str) -> str:
    return f"{INDEX_URL}/ind_{re.sub(r'[^a-z0-9]', '', name.lower())}list.csv"


def parse_index(text: str) -> list[str]:
    reader = csv.DictReader(io.StringIO(text))
    if "Symbol" not in (reader.fieldnames or []):
        raise ValueError("no index by that name on niftyindices.com")
    return [row["Symbol"].strip() for row in reader if row["Symbol"]]


def fetch_index(name: str) -> list[str]:
    try:
        return parse_index(_get(index_url(name)).text)
    except httpx.HTTPStatusError:
        raise ValueError("no index by that name on niftyindices.com") from None
