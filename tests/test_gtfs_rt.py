"""Unit tests for the GTFS-Realtime parser/upserter.

We build protobuf payloads in memory using the official bindings and feed them
through the parser, so we don't depend on the network or the real feed shape.
"""

from __future__ import annotations

from google.transit import gtfs_realtime_pb2

from app.db import db
from app.models import Route, Stop, Trip, TripUpdateLive
from app.services.gtfs_rt import parse_trip_updates, upsert_trip_updates


def _build_payload(entries: list[dict]) -> bytes:
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = 1_700_000_000
    for i, e in enumerate(entries):
        ent = feed.entity.add()
        ent.id = str(i)
        tu = ent.trip_update
        tu.trip.trip_id = e["trip_id"]
        for s in e["stop_time_updates"]:
            stu = tu.stop_time_update.add()
            stu.stop_id = s["stop_id"]
            if "arrival_delay" in s:
                stu.arrival.delay = s["arrival_delay"]
            if "departure_delay" in s:
                stu.departure.delay = s["departure_delay"]
            if "departure_time" in s:
                stu.departure.time = s["departure_time"]
    return feed.SerializeToString()


def test_parse_trip_updates_extracts_one_row_per_stop():
    payload = _build_payload(
        [
            {
                "trip_id": "T1",
                "stop_time_updates": [
                    {"stop_id": "S1", "arrival_delay": 60, "departure_delay": 60},
                    {"stop_id": "S2", "departure_delay": 120, "departure_time": 1_700_000_500},
                ],
            },
            {
                "trip_id": "T2",
                "stop_time_updates": [
                    {"stop_id": "S1", "arrival_delay": 0, "departure_delay": 0},
                ],
            },
        ]
    )
    rows = parse_trip_updates(payload)
    assert len(rows) == 3

    by_key = {(r["trip_id"], r["stop_id"]): r for r in rows}
    assert by_key[("T1", "S1")]["arrival_delay"] == 60
    assert by_key[("T1", "S2")]["departure_time_unix"] == 1_700_000_500
    assert by_key[("T2", "S1")]["departure_delay"] == 0


def test_parse_trip_updates_skips_entries_without_trip_id():
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    feed.header.timestamp = 1_700_000_000
    ent = feed.entity.add()
    ent.id = "x"
    ent.trip_update.trip.trip_id = ""  # empty
    stu = ent.trip_update.stop_time_update.add()
    stu.stop_id = "S1"
    payload = feed.SerializeToString()

    assert parse_trip_updates(payload) == []


def test_upsert_replaces_previous_prediction(app):
    with app.app_context():
        # First write
        upsert_trip_updates(
            [
                {
                    "trip_id": "T1",
                    "stop_id": "S1",
                    "arrival_delay": 60,
                    "departure_delay": 60,
                    "arrival_time_unix": 100,
                    "departure_time_unix": 110,
                    "schedule_relationship": "SCHEDULED",
                    "observed_at": _now(),
                }
            ]
        )
        # Second write for the same key with a fresher prediction
        upsert_trip_updates(
            [
                {
                    "trip_id": "T1",
                    "stop_id": "S1",
                    "arrival_delay": 90,
                    "departure_delay": 90,
                    "arrival_time_unix": 130,
                    "departure_time_unix": 140,
                    "schedule_relationship": "SCHEDULED",
                    "observed_at": _now(),
                }
            ]
        )
        rows = db.session.query(TripUpdateLive).all()
        assert len(rows) == 1
        assert rows[0].arrival_delay == 90
        assert rows[0].departure_time_unix == 140


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)
