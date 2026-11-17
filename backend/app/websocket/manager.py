import time
from typing import Any, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """Room-keyed WebSocket connection manager for Trip War Room synchronization (PRD Section 9.3)."""

    def __init__(self) -> None:
        self._rooms: Dict[str, Set[WebSocket]] = {}

    async def connect(self, trip_id: str, websocket: WebSocket) -> int:
        await websocket.accept()
        if trip_id not in self._rooms:
            self._rooms[trip_id] = set()
        self._rooms[trip_id].add(websocket)
        return len(self._rooms[trip_id])

    def disconnect(self, trip_id: str, websocket: WebSocket) -> int:
        if trip_id in self._rooms:
            self._rooms[trip_id].discard(websocket)
            if not self._rooms[trip_id]:
                del self._rooms[trip_id]
                return 0
            return len(self._rooms[trip_id])
        return 0

    async def broadcast_to_room(
        self, trip_id: str, event_name: str, payload: Dict[str, Any]
    ) -> None:
        """Broadcast standard PRD WebSocket event envelope to all clients in a Trip Room."""
        envelope = {
            "event": event_name,
            "tripId": trip_id,
            "payload": payload,
            "ts": int(time.time() * 1000),
        }
        connections = list(self._rooms.get(trip_id, set()))
        for connection in connections:
            await connection.send_json(envelope)


ws_manager = ConnectionManager()
