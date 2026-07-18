"""Provider adapters. Mock only, by design -- see docs/adr/0001-stack.md."""

from gateway.providers.base import (
    ProviderError,
    ProviderRejectedBeforeAccept,
    ProviderResult,
    ProviderTimeout,
    ProviderUsage,
)
from gateway.providers.mock import MockMode, MockProvider

__all__ = [
    "MockMode",
    "MockProvider",
    "ProviderError",
    "ProviderRejectedBeforeAccept",
    "ProviderResult",
    "ProviderTimeout",
    "ProviderUsage",
]
