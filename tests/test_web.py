from datetime import datetime, timezone

from app.db import db
from app.models import Route, Stop, Trip, TripUpdateLive


def _seed(app):
    with app.app_context():
        db.session.add_all(
            [
                Stop(stop_id="70172", stop_name="TERMINI MA"),
                Stop(stop_id="70173", stop_name="TERMINI MB"),
                Route(
                    route_id="R8",
                    route_short_name="8",
                    route_long_name="Casaletto / Venezia",
                    route_type=0,
                ),
                Trip(trip_id="T1", route_id="R8", trip_headsign="Casaletto"),
                TripUpdateLive(
                    trip_id="T1",
                    stop_id="70172",
                    arrival_delay=60,
                    departure_delay=60,
                    departure_time_unix=int(datetime.now(timezone.utc).timestamp()) + 120,
                    schedule_relationship="SCHEDULED",
                    observed_at=datetime.now(timezone.utc),
                ),
            ]
        )
        db.session.commit()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json == {"status": "ok"}


def test_index_search_finds_stop(app, client):
    _seed(app)
    r = client.get("/?q=termini")
    assert r.status_code == 200
    assert b"TERMINI MA" in r.data
    assert b"70172" in r.data


def test_stop_detail_shows_live_departure(app, client):
    _seed(app)
    r = client.get("/stop/70172")
    assert r.status_code == 200
    assert b"Casaletto" in r.data  # headsign
    assert b"+1 min" in r.data     # 60s delay formatted


def test_stop_detail_404(app, client):
    _seed(app)
    r = client.get("/stop/does-not-exist")
    assert r.status_code == 404


def test_api_search(app, client):
    _seed(app)
    r = client.get("/api/stops/search?q=termini")
    assert r.status_code == 200
    payload = r.get_json()
    assert any(x["stop_id"] == "70172" for x in payload["results"])


def test_api_departures(app, client):
    _seed(app)
    r = client.get("/api/stops/70172/departures")
    assert r.status_code == 200
    payload = r.get_json()
    assert len(payload["results"]) == 1
    assert payload["results"][0]["route_short_name"] == "8"
    assert payload["results"][0]["departure_delay"] == 60
