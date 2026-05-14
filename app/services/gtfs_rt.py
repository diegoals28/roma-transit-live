"""Poll the GTFS-Realtime ``trip_updates`` feed and upsert into the DB.

We use the official ``gtfs-realtime-bindings`` package for the protobuf schema;
no hand-rolled parsing.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import requests
from google.transit import gtfs_realtime_pb2  # type: ignore[import-not-found]
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..db import db
from ..models import TripUpdateLive

logger = logging.getLogger(__name__)

_SCHEDULE_RELATIONSHIPS = {
    0: "SCHEDULED",
    1: "SKIPPED",
    2: "NO_DATA",
    3: "UNSCHEDULED",
}


def fetch_trip_updates(url: str, timeout: int = 30) -> bytes:
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.content


def parse_trip_updates(payload: bytes) -> list[dict]:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(payload)

    rows: list[dict] = []
    observed_at = datetime.now(timezone.utc)

    for entity in feed.entity:
        if not entity.HasField("trip_update"):
            continue
        tu = entity.trip_update
        trip_id = tu.trip.trip_id
        if not trip_id:
            continue
        for stu in tu.stop_time_update:
            stop_id = stu.stop_id
            if not stop_id:
                continue
            arrival_delay = stu.arrival.delay if stu.HasField("arrival") else None
            departure_delay = (
                stu.departure.delay if stu.HasField("departure") else None
            )
            arrival_time_unix = (
                int(stu.arrival.time)
                if stu.HasField("arrival") and stu.arrival.time
                else None
            )
            departure_time_unix = (
                int(stu.departure.time)
                if stu.HasField("departure") and stu.departure.time
                else None
            )
            rel = _SCHEDULE_RELATIONSHIPS.get(stu.schedule_relationship)
            rows.append(
                {
                    "trip_id": trip_id,
                    "stop_id": stop_id,
                    "arrival_delay": arrival_delay,
                    "departure_delay": departure_delay,
                    "arrival_time_unix": arrival_time_unix,
                    "departure_time_unix": departure_time_unix,
                    "schedule_relationship": rel,
                    "observed_at": observed_at,
                }
            )
    return rows


# SQLite caps SQL variables per statement (~32k since 3.32, 999 before).
# Chunk to stay safely below the limit on any version: ~8 columns × 500 = 4000.
_UPSERT_CHUNK_SIZE = 500


def _upsert_chunk(table, rows: list[dict], dialect: str, update_cols: dict) -> None:
    if dialect == "postgresql":
        stmt = pg_insert(table).values(rows)
        excluded = {k: stmt.excluded[k] for k in update_cols}
        stmt = stmt.on_conflict_do_update(
            index_elements=["trip_id", "stop_id"], set_=excluded
        )
        db.session.execute(stmt)
    elif dialect == "sqlite":
        stmt = sqlite_insert(table).values(rows)
        excluded = {k: stmt.excluded[k] for k in update_cols}
        stmt = stmt.on_conflict_do_update(
            index_elements=["trip_id", "stop_id"], set_=excluded
        )
        db.session.execute(stmt)
    else:
        # Fallback for other dialects: delete then insert.
        from sqlalchemy import tuple_

        keys = [(r["trip_id"], r["stop_id"]) for r in rows]
        db.session.query(TripUpdateLive).filter(
            tuple_(TripUpdateLive.trip_id, TripUpdateLive.stop_id).in_(keys)
        ).delete(synchronize_session=False)
        db.session.execute(table.insert(), rows)


def upsert_trip_updates(rows: list[dict]) -> int:
    if not rows:
        return 0

    dialect = db.engine.dialect.name
    table = TripUpdateLive.__table__
    update_cols = {
        c.name: c
        for c in (
            table.c.arrival_delay,
            table.c.departure_delay,
            table.c.arrival_time_unix,
            table.c.departure_time_unix,
            table.c.schedule_relationship,
            table.c.observed_at,
        )
    }

    for i in range(0, len(rows), _UPSERT_CHUNK_SIZE):
        _upsert_chunk(table, rows[i : i + _UPSERT_CHUNK_SIZE], dialect, update_cols)

    db.session.commit()
    return len(rows)


def poll_once(url: str) -> int:
    payload = fetch_trip_updates(url)
    rows = parse_trip_updates(payload)
    written = upsert_trip_updates(rows)
    logger.info("Wrote %d trip_update rows from %s", written, url)
    return written
