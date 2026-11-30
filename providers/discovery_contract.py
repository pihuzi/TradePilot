"""Common contract and factory registry for candidate discovery Providers."""

from abc import ABC, abstractmethod
import re
from typing import Callable

from domain.common import url
from domain.company_identity import normalize_name


class DiscoveryProviderError(ValueError):
    """A Provider cannot be selected or did not return usable candidates."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class DiscoveryProvider(ABC):
    name: str
    source_type: str

    @abstractmethod
    def search(self, query: str, filters: dict, limit: int) -> list[dict]:
        """Return candidate records with name, source type, URL and reason."""


_FACTORIES: dict[str, Callable[[dict], DiscoveryProvider]] = {}


def register_provider(kind: str, factory: Callable[[dict], DiscoveryProvider]) -> None:
    """Register a new source type without changing Skill dispatch code."""
    if not isinstance(kind, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', kind):
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Provider type must be a simple name')
    if not callable(factory) or kind in _FACTORIES:
        raise DiscoveryProviderError('INVALID_PROVIDER', f'Provider type unavailable: {kind}')
    _FACTORIES[kind] = factory


def create_provider(source: dict) -> DiscoveryProvider:
    if not isinstance(source, dict):
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Provider configuration must be an object')
    kind = source.get('type')
    if not isinstance(kind, str):
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Provider type must be a string')
    if kind not in _FACTORIES:
        raise DiscoveryProviderError('UNKNOWN_PROVIDER', f'Unknown discovery source: {kind}')
    provider = _FACTORIES[kind](source)
    if not isinstance(provider, DiscoveryProvider):
        raise DiscoveryProviderError('INVALID_PROVIDER', f'{kind} factory returned invalid Provider')
    if not isinstance(getattr(provider, 'name', None), str) or not provider.name.strip():
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Provider name is required')
    if not isinstance(getattr(provider, 'source_type', None), str) or not provider.source_type.strip():
        raise DiscoveryProviderError('INVALID_PROVIDER', 'Provider source type is required')
    return provider


def validate_result(provider: DiscoveryProvider, item: dict) -> None:
    if not isinstance(item, dict):
        raise DiscoveryProviderError('INVALID_RESULT', f'{provider.name} result must be an object')
    try:
        normalize_name(item.get('name'))
        url(item.get('source_url'))
        if item.get('website'):
            url(item['website'])
    except ValueError as exc:
        raise DiscoveryProviderError('INVALID_RESULT', f'{provider.name}: {exc}') from exc
    if item.get('source_type') != provider.source_type:
        raise DiscoveryProviderError('INVALID_RESULT', f'{provider.name}: source_type mismatch')
    reason = item.get('discovery_reason')
    if not isinstance(reason, str) or not reason.strip():
        raise DiscoveryProviderError('INVALID_RESULT', f'{provider.name}: discovery_reason is required')
