from app.modules.market_data.interfaces import MarketDataProvider
from app.modules.market_data.providers.demo import DemoProvider


def build_providers() -> dict[str, MarketDataProvider]:
    """Adapters by `data_sources.name`. Real vendor adapters are registered here in Phase 2."""
    providers: list[MarketDataProvider] = [DemoProvider()]
    return {provider.name: provider for provider in providers}
