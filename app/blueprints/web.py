from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, render_template, request
from sqlalchemy import func, or_

from ..db import db
from ..models import Route, Stop, Trip, TripUpdateLive

web_bp = Blueprint("web", __name__)


def _format_delay(seconds: int | None) -> str:
    if seconds is None:
        return "—"
    if seconds == 0:
        return "on time"
    sign = "+" if seconds > 0 else "−"
    abs_s = abs(seconds)
    if abs_s < 60:
        return f"{sign}{abs_s}s"
    minutes, sec = divmod(abs_s, 60)
    if sec == 0:
        return f"{sign}{minutes} min"
    return f"{sign}{minutes}m {sec}s"


@web_bp.get("/")
def index():
    query = (request.args.get("q") or "").strip()
    stops: list[Stop] = []
    if query and len(query) >= 2:
        like = f"%{query.lower()}%"
        stops = (
            db.session.query(Stop)
            .filter(
                or_(
                    func.lower(Stop.stop_name).like(like),
                    Stop.stop_id == query,
                )
            )
            .order_by(Stop.stop_name)
            .limit(40)
            .all()
        )

    total_stops = db.session.query(func.count(Stop.stop_id)).scalar() or 0
    total_routes = db.session.query(func.count(Route.route_id)).scalar() or 0
    last_update_dt: datetime | None = (
        db.session.query(func.max(TripUpdateLive.observed_at)).scalar()
    )
    return render_template(
        "index.html",
        query=query,
        stops=stops,
        total_stops=total_stops,
        total_routes=total_routes,
        last_update=last_update_dt,
        now=datetime.now(timezone.utc),
    )


@web_bp.get("/stop/<stop_id>")
def stop_detail(stop_id: str):
    stop: Stop | None = db.session.get(Stop, stop_id)
    if stop is None:
        return render_template("stop.html", stop=None, departures=[]), 404

    rows = (
        db.session.query(TripUpdateLive, Trip, Route)
        .join(Trip, Trip.trip_id == TripUpdateLive.trip_id)
        .join(Route, Route.route_id == Trip.route_id)
        .filter(TripUpdateLive.stop_id == stop_id)
        .order_by(
            TripUpdateLive.departure_time_unix.is_(None),
            TripUpdateLive.departure_time_unix.asc(),
        )
        .limit(40)
        .all()
    )

    now_unix = int(datetime.now(timezone.utc).timestamp())
    departures = []
    for tu, trip, route in rows:
        eta_unix = tu.departure_time_unix or tu.arrival_time_unix
        if eta_unix and eta_unix < now_unix - 300:
            # Stale by more than 5 minutes — probably a leftover prediction.
            continue
        eta = (
            datetime.fromtimestamp(eta_unix, tz=timezone.utc) if eta_unix else None
        )
        departures.append(
            {
                "route_short_name": route.route_short_name or route.route_id,
                "route_long_name": route.route_long_name,
                "headsign": trip.trip_headsign or "—",
                "eta": eta,
                "delay_text": _format_delay(
                    tu.departure_delay
                    if tu.departure_delay is not None
                    else tu.arrival_delay
                ),
                "schedule_relationship": tu.schedule_relationship or "",
                "observed_at": tu.observed_at,
            }
        )

    return render_template(
        "stop.html",
        stop=stop,
        departures=departures,
        now=datetime.now(timezone.utc),
    )
