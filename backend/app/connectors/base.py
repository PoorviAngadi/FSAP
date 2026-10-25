"""Common connector interface (SRS 3.5 design consequence, NFR-MAIN-04).

A connector reads one Source and returns CollectedPost objects. It may update
source.config to remember its position (offset, last message id, cursor).
Adding a platform = adding one class here; the pipeline does not change.
"""

from abc import ABC, abstractmethod

from app.models import Source
from app.services.intake import CollectedPost


class ConnectorError(RuntimeError):
    pass


class NotEnabled(ConnectorError):
    """Connector needs credentials or platform approval that are not configured (Tier B)."""


class Connector(ABC):
    tier = "A"

    def __init__(self, source: Source):
        self.source = source

    @abstractmethod
    def validate(self) -> str:
        """Check access; return a human-readable status or raise ConnectorError."""

    @abstractmethod
    def fetch(self) -> list[CollectedPost]:
        """Return new posts since the last call."""
