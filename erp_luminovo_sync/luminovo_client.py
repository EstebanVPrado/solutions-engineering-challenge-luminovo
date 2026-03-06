"""
Luminovo API client with retry logic, rate limit handling, and error handling.
"""

import logging
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

# Luminovo API requires this Accept header for the offers data model
OFFERS_ACCEPT_HEADER = "application/api.luminovo.offers-v1+json"


class LuminovoAPIError(Exception):
    """Base exception for Luminovo API errors."""

    def __init__(self, message: str, status_code: int | None = None, response_body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class LuminovoClient:
    """
    Client for Luminovo Offers/Inventory API.
    Handles authentication, retries, timeouts, and rate limits.
    """

    def __init__(
        self,
        api_token: str,
        base_url: str = "https://api.luminovo.com",
        max_retries: int = 3,
        retry_delay: float = 2.0,
        timeout: int = 30,
        use_token_directly: bool = False,
    ):
        self.api_token = api_token
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.timeout = timeout
        self.use_token_directly = use_token_directly
        self._access_token: str | None = None

    def _get_access_token(self) -> str:
        """
        Get Bearer token. If use_token_directly, use API token as Bearer.
        Otherwise exchange via POST /token.
        """
        if self.use_token_directly:
            return self.api_token

        if self._access_token:
            return self._access_token

        url = f"{self.base_url}/token"
        payload = {"token": self.api_token}
        headers = {"Content-Type": "application/json"}

        try:
            resp = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
            self._access_token = data.get("access_token") or data.get("token")
            if not self._access_token:
                raise LuminovoAPIError(
                    "Token response did not contain access_token",
                    status_code=resp.status_code,
                    response_body=data,
                )
            return self._access_token
        except requests.RequestException as e:
            raise LuminovoAPIError(
                f"Failed to obtain access token: {e}",
                status_code=getattr(e.response, "status_code", None) if hasattr(e, "response") else None,
                response_body=getattr(e.response, "text", None) if hasattr(e, "response") else None,
            )

    def _is_retryable(self, status_code: int) -> bool:
        """Determine if we should retry on this status code."""
        return status_code in (408, 429, 500, 502, 503, 504)

    def _wait_for_retry(self, attempt: int, status_code: int | None) -> None:
        """Wait before retry, with optional backoff for rate limits."""
        delay = self.retry_delay
        if status_code == 429:
            # Rate limit: use longer backoff
            delay = min(60, delay * (2 ** attempt))
        else:
            delay = delay * (1.5 ** attempt)
        logger.warning("Waiting %.1fs before retry %d/%d", delay, attempt + 1, self.max_retries)
        time.sleep(delay)

    def import_offers(self, offers: list[dict[str, Any]], import_context: str = "") -> list[dict[str, Any]]:
        """
        Import offers/inventory to Luminovo via POST /offers/import.
        Returns list of response items (207 Multi-Status).
        """
        if not offers:
            return []

        token = self._get_access_token()
        url = f"{self.base_url}/offers/import"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": OFFERS_ACCEPT_HEADER,
        }

        # Add import_context to each offer if provided
        payload = []
        for i, offer in enumerate(offers):
            item = dict(offer)
            if import_context:
                item["import_context"] = import_context
            # Include key for tracking which request maps to which response
            item["key"] = {"index": i, "part": offer.get("part")}
            payload.append(item)

        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=self.timeout,
                )

                if resp.status_code == 207:
                    # Multi-Status: parse response
                    data = resp.json()
                    if isinstance(data, list):
                        return data
                    if isinstance(data, dict) and "results" in data:
                        return data["results"]
                    return [data] if data else []

                if resp.status_code in (200, 201):
                    data = resp.json()
                    return data if isinstance(data, list) else [data]

                if not self._is_retryable(resp.status_code) or attempt == self.max_retries:
                    raise LuminovoAPIError(
                        f"Offers import failed: {resp.status_code} - {resp.text[:500]}",
                        status_code=resp.status_code,
                        response_body=resp.text,
                    )

                self._wait_for_retry(attempt, resp.status_code)

            except requests.Timeout as e:
                last_error = LuminovoAPIError(f"Request timeout: {e}")
                if attempt < self.max_retries:
                    self._wait_for_retry(attempt, None)
                else:
                    raise last_error
            except requests.RequestException as e:
                last_error = LuminovoAPIError(str(e))
                if attempt < self.max_retries:
                    self._wait_for_retry(attempt, getattr(e.response, "status_code", None) if hasattr(e, "response") else None)
                else:
                    raise last_error

        if last_error:
            raise last_error
        return []
