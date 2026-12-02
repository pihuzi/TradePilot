"""Select a safe cache key for pinned models and freshly resolved aliases."""


DYNAMIC_MODELS = frozenset({'latest', 'default', 'auto', 'jev-latest', 'jev-default'})


def cache_model_version(provider, requested_model):
    resolver = getattr(provider, 'resolve_model', None) if provider is not None else None
    if callable(resolver):
        try:
            resolved = resolver(requested_model)
        except Exception:
            return None
        return resolved.strip() if isinstance(resolved, str) and resolved.strip() else None
    if isinstance(requested_model, str) and requested_model.strip():
        normalized = requested_model.strip().lower()
        if normalized not in DYNAMIC_MODELS and not normalized.endswith(('-latest', '-default', '-auto')):
            return requested_model.strip()
    return None
