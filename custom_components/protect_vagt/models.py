"""Data models for Protect Vagt."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class PlateRecord:
    """Represents a single license plate observation."""

    plate: str
    known: bool
    owner: str
    timestamp: datetime
    source: str
    is_test: bool = False

    def as_dict(self) -> dict[str, Any]:
        """Serialize record for entity state attributes."""
        return {
            "plate": self.plate,
            "known": self.known,
            "owner": self.owner,
            "timestamp": self.timestamp.isoformat(),
            "source": self.source,
            "test": self.is_test,
        }


@dataclass
class ProtectVagtState:
    """Snapshot of Protect Vagt runtime state exposed to entities."""

    personvagt_enabled: bool = True
    nummerpladevagt_enabled: bool = True
    person_detected: bool = False
    unknown_plate_active: bool = False
    paused_until: datetime | None = None
    last_event: str = "Ingen hændelser"
    last_event_attrs: dict[str, Any] = field(default_factory=dict)
    last_plate: str = "Ingen"
    last_plate_attrs: dict[str, Any] = field(default_factory=dict)
    events_today: int = 0
    plate_history: list[dict[str, Any]] = field(default_factory=list)
