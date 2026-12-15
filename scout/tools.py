"""The jobs API (Adzuna) exposed as a LangChain tool the model can call."""
import os
import time
import requests
from langchain_core.tools import tool

BASE = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


def _fetch_page(country: str, page: int, params: dict) -> dict:
    """One HTTP call with backoff on rate limits / server errors / timeouts."""
    last = "unknown error"
    for attempt in range(3):
        try:
            r = requests.get(BASE.format(country=country, page=page), params=params, timeout=15)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"HTTP {r.status_code}"
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:120]}")
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 ** attempt)
    raise RuntimeError(last)


def _normalise(r: dict) -> dict:
    return {
        "id": str(r.get("id")),
        "title": r.get("title", ""),
        "company": (r.get("company") or {}).get("display_name", "") or "Unknown",
        "location": (r.get("location") or {}).get("display_name", ""),
        "salary_min": r.get("salary_min"),
        "salary_max": r.get("salary_max"),
        "salary_predicted": str(r.get("salary_is_predicted", "0")) == "1",
        "created": r.get("created", ""),
        "description": r.get("description", ""),
        "url": r.get("redirect_url", ""),
    }


@tool
def search_jobs(country: str, what: str, where: str = "", max_days_old: int = 30, pages: int = 2) -> dict:
    """Search real job postings via the Adzuna API.

    Args:
        country: Adzuna country code, lowercase (in, us, gb, au, ca, de, ...).
        what: job title / keywords, e.g. 'data analyst'.
        where: location text, e.g. 'Bangalore'. Empty = whole country.
        max_days_old: only postings newer than this many days.
        pages: number of result pages to pull (50 postings each, max 4).
    Returns: {"postings": [...], "error": str | None}
    """
    app_id, app_key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        return {"postings": [], "error": "ADZUNA_APP_ID / ADZUNA_APP_KEY not set"}
    params = {"app_id": app_id, "app_key": app_key, "results_per_page": 50, "what": what,
              "max_days_old": max_days_old, "content-type": "application/json"}
    if where:
        params["where"] = where
    out, error = [], None
    for page in range(1, max(1, min(pages, 4)) + 1):
        try:
            data = _fetch_page(country, page, params)
        except Exception as e:  # keep partial results, report the error
            error = f"{what!r} page {page}: {e}"
            break
        results = data.get("results", [])
        out += [_normalise(r) for r in results]
        if len(results) < 50:
            break
    return {"postings": out, "error": error}
