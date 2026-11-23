"""Classify HTTP failures without disclosing credentials or provider response bodies."""

import httpx

from .base import (
    ProviderError,
    ProviderMediaError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)

HTTP_TIMEOUT_SECONDS = 20.0


def response_json(response: httpx.Response, provider: str) -> object:
    status = response.status_code
    if status == 429:
        raise ProviderRateLimitError(f"{provider} rate limit or quota reached")
    if status in (401, 403, 404):
        raise ProviderUnavailableError(f"{provider} is unavailable (HTTP {status})")
    if status == 413:
        raise ProviderMediaError(
            "media_too_large", f"{provider} rejected the media size"
        )
    if status == 415:
        raise ProviderMediaError(
            "unsupported_media_format", f"{provider} rejected the media format"
        )
    if not response.is_success:
        raise ProviderError(f"{provider} request failed (HTTP {status})")

    try:
        return response.json()
    except ValueError as exc:
        raise ProviderError(f"{provider} returned an invalid response") from exc
