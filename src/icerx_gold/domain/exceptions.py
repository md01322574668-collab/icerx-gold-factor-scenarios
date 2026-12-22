"""Stable failures shared by independent plugins and application adapters."""


class ProviderFetchError(RuntimeError):
    """An explicitly selected provider could not return trustworthy observations."""


class RateLimitError(ProviderFetchError):
    """Provider rate limiting persisted after the bounded retry budget."""


class FactorComputationError(ValueError):
    """The plugin received data that violate its calculation contract."""


class EditionNotFoundError(KeyError):
    """One or more requested editions are absent."""
