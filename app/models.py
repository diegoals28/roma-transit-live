from datetime import datetime, timezone

from sqlalchemy import Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import db


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Stop(db.Model):
    __tablename__ = "stops"

    stop_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    stop_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    stop_lat: Mapped[float | None] = mapped_column(Float)
    stop_lon: Mapped[float | None] = mapped_column(Float)


class Route(db.Model):
    __tablename__ = "routes"

    route_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    route_short_name: Mapped[str | None] = mapped_column(String(64))
    route_long_name: Mapped[str | None] = mapped_column(String(255))
    route_type: Mapped[int | None] = mapped_column(Integer)
    route_color: Mapped[str | None] = mapped_column(String(8))


class Trip(db.Model):
    __tablename__ = "trips"

    trip_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    route_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("routes.route_id"), nullable=False, index=True
    )
    trip_headsign: Mapped[str | None] = mapped_column(String(255))

    route: Mapped[Route] = relationship(Route, lazy="joined")


class TripUpdateLive(db.Model):
    """One row per (trip_id, stop_id) — upserted by the GTFS-RT poller.

    Holds the most recent prediction for that trip's call at that stop.
    """

    __tablename__ = "trip_updates_live"

    trip_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    stop_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    arrival_delay: Mapped[int | None] = mapped_column(Integer)
    departure_delay: Mapped[int | None] = mapped_column(Integer)
    arrival_time_unix: Mapped[int | None] = mapped_column(Integer)
    departure_time_unix: Mapped[int | None] = mapped_column(Integer)
    schedule_relationship: Mapped[str | None] = mapped_column(String(32))
    observed_at: Mapped[datetime] = mapped_column(default=_utcnow, nullable=False)

    __table_args__ = (
        Index("ix_trip_updates_live_stop_observed", "stop_id", "observed_at"),
    )
