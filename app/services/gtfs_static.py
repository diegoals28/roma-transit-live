"""Download and load the static GTFS feed.

We only ingest the three tables the live dashboard needs: ``stops``, ``routes``,
``trips``. ``stop_times.txt`` is the largest file in the bundle (often hundreds
of MB) and the dashboard never reads from it — live trip updates already carry
their own ``stop_id`` references.
"""

from __future__ import annotations

import csv
import io
import logging
from typing import Iterable
from zipfile import ZipFile

import requests

from ..db import db
from ..models import Route, Stop, Trip

logger = logging.getLogger(__name__)


def _safe_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _safe_float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _open_csv(zf: ZipFile, name: str) -> Iterable[dict[str, str]]:
    with zf.open(name) as raw:
        # GTFS spec mandates UTF-8 with optional BOM. utf-8-sig handles both.
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


def download_gtfs_zip(url: str, timeout: int = 120) -> bytes:
    logger.info("Downloading static GTFS from %s", url)
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    logger.info("Downloaded %d bytes", len(response.content))
    return response.content


def load_static(url: str, *, batch_size: int = 5000) -> dict[str, int]:
    """Replace the contents of stops/routes/trips with the latest static feed.

    Returns a dict with row counts per table.
    """
    payload = download_gtfs_zip(url)

    counts = {"stops": 0, "routes": 0, "trips": 0}

    with ZipFile(io.BytesIO(payload)) as zf:
        names = set(zf.namelist())
        for required in ("stops.txt", "routes.txt", "trips.txt"):
            if required not in names:
                raise RuntimeError(f"GTFS bundle is missing {required}")

        # Wipe and reload — at this scale (~10k stops, ~400 routes, ~30k trips
        # for ATAC Roma) it's faster and simpler than diffing.
        db.session.query(Trip).delete()
        db.session.query(Route).delete()
        db.session.query(Stop).delete()
        db.session.commit()

        batch: list[Stop] = []
        for row in _open_csv(zf, "stops.txt"):
            batch.append(
                Stop(
                    stop_id=row["stop_id"],
                    stop_name=row.get("stop_name", ""),
                    stop_lat=_safe_float(row.get("stop_lat")),
                    stop_lon=_safe_float(row.get("stop_lon")),
                )
            )
            if len(batch) >= batch_size:
                db.session.bulk_save_objects(batch)
                counts["stops"] += len(batch)
                batch.clear()
        if batch:
            db.session.bulk_save_objects(batch)
            counts["stops"] += len(batch)
            batch.clear()
        db.session.commit()

        for row in _open_csv(zf, "routes.txt"):
            batch.append(
                Route(
                    route_id=row["route_id"],
                    route_short_name=row.get("route_short_name") or None,
                    route_long_name=row.get("route_long_name") or None,
                    route_type=_safe_int(row.get("route_type")),
                    route_color=(row.get("route_color") or None),
                )
            )
            if len(batch) >= batch_size:
                db.session.bulk_save_objects(batch)
                counts["routes"] += len(batch)
                batch.clear()
        if batch:
            db.session.bulk_save_objects(batch)
            counts["routes"] += len(batch)
            batch.clear()
        db.session.commit()

        for row in _open_csv(zf, "trips.txt"):
            batch.append(
                Trip(
                    trip_id=row["trip_id"],
                    route_id=row["route_id"],
                    trip_headsign=row.get("trip_headsign") or None,
                )
            )
            if len(batch) >= batch_size:
                db.session.bulk_save_objects(batch)
                counts["trips"] += len(batch)
                batch.clear()
        if batch:
            db.session.bulk_save_objects(batch)
            counts["trips"] += len(batch)
            batch.clear()
        db.session.commit()

    logger.info("Static load complete: %s", counts)
    return counts
