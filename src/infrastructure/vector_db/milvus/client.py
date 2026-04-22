from __future__ import annotations
import logging
from pymilvus import connections, utility

logger = logging.getLogger(__name__)


class MilvusClient:
    """Singleton wrapper for Milvus connection lifecycle."""

    _connected: bool = False

    def __init__(self, host: str, port: int) -> None:
        self._host = host
        self._port = port

    def connect(self) -> None:
        if not self._connected:
            connections.connect(
                alias="default",
                host=self._host,
                port=str(self._port),
            )
            self._connected = True
            logger.info(f"Milvus connected: {self._host}:{self._port}")

    def disconnect(self) -> None:
        if self._connected:
            connections.disconnect("default")
            self._connected = False
            logger.info("Milvus disconnected")

    def is_connected(self) -> bool:
        return self._connected

    def collection_exists(self, name: str) -> bool:
        return utility.has_collection(name)
