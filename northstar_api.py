"""Small, dependency-free helpers for the Streamlit-to-Django API boundary."""

from collections.abc import Callable
from typing import Any


PageFetcher = Callable[[str, int], Any]


def clear_authentication_state(state: Any) -> None:
    """Remove all client-side identity and school context after authentication expires."""
    state["api_token"] = ""
    state["api_user"] = ""
    state["api_schools"] = []
    state["active_school"] = None
    state["active_page"] = "Sign in"
    # Rotate the next widget key without mutating a widget already instantiated this run.
    state["auth_session_version"] = int(state.get("auth_session_version", 0)) + 1


def handle_api_status(status_code: int, state: Any) -> str | None:
    """Return safe user-facing guidance for authentication/authorization failures."""
    if status_code == 401:
        clear_authentication_state(state)
        return "Your session expired. Please sign in again."
    if status_code == 403:
        return "Your account is signed in, but it does not have permission to perform this action in the selected school."
    return None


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
