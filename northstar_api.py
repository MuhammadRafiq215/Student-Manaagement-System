"""Small, dependency-free helpers for the Streamlit-to-Django API boundary."""

from collections.abc import Callable
from typing import Any


PageFetcher = Callable[[str, int], Any]


def collect_paginated_records(fetch_page: PageFetcher, path: str, *, max_pages: int = 100) -> list[dict]:
    """Collect every DRF page; never silently return a truncated register.

    fetch_page receives the endpoint and a 1-based page number. Plain list
    responses remain supported for endpoints that intentionally disable pagination.
    Reaching the safety ceiling while more pages remain raises an error.
    """
    if max_pages < 1:
        raise ValueError("max_pages must be at least 1")

    records: list[dict] = []
    for page in range(1, max_pages + 1):
        payload = fetch_page(path, page)
        if isinstance(payload, list):
            if page == 1:
                return payload
            raise ValueError("API response changed from paginated to unpaginated mid-collection")
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ValueError("Expected a list response or a paginated response containing results")
        records.extend(payload["results"])
        if not payload.get("next"):
            return records
    raise RuntimeError(
        f"The API collection exceeds the {max_pages}-page safety limit; narrow the register or increase the limit deliberately."
    )
