"""Registry for explicitly configured provider instances; never chooses a fallback."""

from ..domain.interfaces import BaseDataProvider


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, BaseDataProvider] = {}

    def register(self, name: str, provider: BaseDataProvider) -> None:
        if not name or name in self._providers or len(self._providers) >= 12:
            raise ValueError("Provide a unique, nonempty name (maximum 12 providers).")
        self._providers[name] = provider

    def select(self, name: str) -> BaseDataProvider:
        return self._providers[name]

    def configured(self) -> tuple[str, ...]:
        """List configured names without networking or publishing credentials."""
        return tuple(self._providers)
