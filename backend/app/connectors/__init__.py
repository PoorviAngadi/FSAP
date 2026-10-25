from app.connectors.base import Connector, ConnectorError, NotEnabled
from app.connectors.meta import FacebookPageConnector, InstagramHashtagConnector
from app.connectors.telegram_bot import TelegramBotConnector
from app.connectors.telegram_client import TelegramClientConnector
from app.connectors.web import WebConnector

REGISTRY: dict[str, type[Connector]] = {
    "telegram_bot": TelegramBotConnector,
    "telegram_client": TelegramClientConnector,
    "web": WebConnector,
    "instagram_hashtag": InstagramHashtagConnector,
    "facebook_page": FacebookPageConnector,
}
SOURCE_TYPES = {k: v.tier for k, v in REGISTRY.items()}


def connector_for(source) -> Connector:
    cls = REGISTRY.get(source.type)
    if not cls:
        raise ConnectorError(f"Unknown source type '{source.type}'")
    return cls(source)


__all__ = ["REGISTRY", "SOURCE_TYPES", "ConnectorError", "NotEnabled", "connector_for"]
