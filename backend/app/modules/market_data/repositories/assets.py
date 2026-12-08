import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import Asset, AssetProviderMapping, DataSource


class AssetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_assets(
        self,
        *,
        asset_class: str | None = None,
        exchange: str | None = None,
        country: str | None = None,
        active_only: bool = True,
    ) -> list[Asset]:
        stmt = select(Asset).order_by(Asset.asset_class, Asset.exchange, Asset.symbol)
        if active_only:
            stmt = stmt.where(Asset.is_active.is_(True))
        if asset_class:
            stmt = stmt.where(Asset.asset_class == asset_class)
        if exchange:
            stmt = stmt.where(Asset.exchange == exchange)
        if country:
            stmt = stmt.where(Asset.country == country)
        return list(self.db.scalars(stmt))

    def get(self, asset_id: uuid.UUID) -> Asset | None:
        return self.db.get(Asset, asset_id)

    def active_mappings(self, asset_id: uuid.UUID) -> list[tuple[AssetProviderMapping, DataSource]]:
        """Active vendor routes for an asset, best priority first (lowest number wins)."""
        stmt = (
            select(AssetProviderMapping, DataSource)
            .join(DataSource, DataSource.id == AssetProviderMapping.source_id)
            .where(AssetProviderMapping.asset_id == asset_id, AssetProviderMapping.is_active)
            .order_by(AssetProviderMapping.priority)
        )
        return [(mapping, source) for mapping, source in self.db.execute(stmt)]
