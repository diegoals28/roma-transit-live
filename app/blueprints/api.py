from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_

from ..db import db
from ..models import Route, Stop, Trip, TripUpdateLive

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.get("/stops/search")
def search_stops():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify(results=[])
    like = f"%{q.lower()}%"
    rows = (
        db.session.query(Stop)
        .filter(
            or_(
                func.lower(Stop.stop_name).like(like),
                Stop.stop_id == q,
            )
        )
        .order_by(Stop.stop_name)
        .limit(20)
        .all()
    )
    return jsonify(
        results=[
            {"stop_id": s.stop_id, "stop_name": s.stop_name}
            for s in rows
        ]
    )


@api_bp.get("/stops/<stop_id>/departures")
def stop_departures(stop_id: str):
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
    return jsonify(
        results=[
            {
                "trip_id": tu.trip_id,
                "route_short_name": route.route_short_name,
                "route_long_name": route.route_long_name,
                "headsign": trip.trip_headsign,
                "arrival_delay": tu.arrival_delay,
                "departure_delay": tu.departure_delay,
                "arrival_time_unix": tu.arrival_time_unix,
                "departure_time_unix": tu.departure_time_unix,
                "schedule_relationship": tu.schedule_relationship,
                "observed_at": tu.observed_at.isoformat() if tu.observed_at else None,
            }
            for tu, trip, route in rows
        ]
    )
