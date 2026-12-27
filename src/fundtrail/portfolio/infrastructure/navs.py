"""Public fund prices from mfapi.in. Only scheme codes are sent."""
from datetime import datetime

import httpx

URL = "https://api.mfapi.in/mf"


def _get(url: str):
    response = httpx.get(url, timeout=60)
    response.raise_for_status()
    return response.json()


def scheme_names() -> dict[str, str]:
    return {str(s["schemeCode"]): s["schemeName"] for s in _get(URL)}


def scheme_info(code: str) -> tuple[str, dict]:
    """The scheme's category and its price on every date."""
    body = _get(f"{URL}/{int(code)}")
    prices = {datetime.strptime(row["date"], "%d-%m-%Y").date(): float(row["nav"])
              for row in body["data"]}
    return body["meta"].get("scheme_category") or "", prices
