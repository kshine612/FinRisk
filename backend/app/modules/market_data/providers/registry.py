from app.modules.market_data.interfaces import FxProvider, MarketDataProvider
from app.modules.market_data.providers.demo import DemoFxProvider, DemoProvider


def build_providers() -> dict[str, MarketDataProvider]:
    """Adapters by `data_sources.name`. Real vendor adapters are registered here in Phase 2."""
    providers: list[MarketDataProvider] = [DemoProvider()]
    return {provider.name: provider for provider in providers}


def build_fx_providers() -> dict[str, FxProvider]:
    providers: list[FxProvider] = [DemoFxProvider()]
    return {provider.name: provider for provider in providers}
