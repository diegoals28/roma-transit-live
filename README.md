# roma-transit-live

A live departure board for Rome public transit (ATAC + Roma TPL — bus, tram, metro), built entirely on **open data**: GTFS static schedules + GTFS-Realtime trip updates published by [Roma Servizi per la Mobilità](https://romamobilita.it) under CC-BY-3.0.

Pick a stop, see what's coming and how late it's running. Everything refreshes from the upstream feed every 30 seconds. No scraping, no proxy rotation, no anti-bot evasion — the data is published for exactly this kind of use.

## Verified against the live feed

The current feed has the city's full network loaded and the RT pipeline writing real predictions:

```
Loaded: {'stops': 8388, 'routes': 434, 'trips': 177188}
Wrote 28033 rows.
```

A request to a real Termini stop (`stop_id 70240`, "TERMINI (MA-MB-FS)") returns predictions like:

```
Bus 649 → ZAMA   −1m 32s   (running early)
Bus 360 → ZAMA   −7m 30s
```

## Stack

- **Flask 3** (app factory) · **SQLAlchemy 2** · **Flask-SQLAlchemy 3**
- **PostgreSQL** in production · **SQLite** for local dev (same code path)
- **gtfs-realtime-bindings** (Google's official protobuf bindings) for the `.pb` feed
- **APScheduler** for periodic ticks (RT poll + daily static refresh)
- **Gunicorn** + **Railway** (`Procfile`, `railway.toml`)
- **pytest** with 9 unit + integration tests

## Highlights

- **Two pipelines, one app**:
  - **Static GTFS loader** — downloads the ~50 MB zip, extracts `stops.txt`, `routes.txt`, `trips.txt`, bulk-loads into the DB. Skips `stop_times.txt` deliberately (it's 90% of the bundle and the live UI doesn't need it — RT trip updates already carry their own `stop_id` references).
  - **GTFS-RT poller** — fetches the protobuf, parses with the official bindings, upserts ~28k rows in chunks per tick.
- **Dialect-aware bulk upsert** — `ON CONFLICT DO UPDATE` for both Postgres (`postgresql.insert`) and SQLite (`sqlite.insert`), with a fallback to `DELETE + INSERT` for any other dialect. Auto-chunked at 500 rows/statement to stay under SQLite's variable cap (a real bug found by running against the production feed: 28k rows / 8 columns = 224k variables, way past SQLite's 32k limit).
- **Scheduler gating** (`RUN_SCHEDULER=true`) — APScheduler only starts in the dedicated process, so multi-worker Gunicorn doesn't double-poll.
- **Stale prediction filter** — the RT feed sometimes carries leftover predictions from buses that already passed. The view prunes any prediction more than 5 minutes in the past so the board stays honest.
- **Auto-refresh** — `<meta http-equiv="refresh" content="30">` on the stop page. Simple, no JS, matches the upstream poll cadence.
- **Server-rendered HTML** with inline CSS, no build step, ~80 lines of Jinja for the whole UI.

## Project layout

```
app/
  __init__.py          # create_app() factory
  config.py            # env-var loading + sqlite default
  db.py                # SQLAlchemy bindings
  models.py            # Stop, Route, Trip, TripUpdateLive
  services/
    gtfs_static.py     # download zip, parse, bulk-load
    gtfs_rt.py         # fetch .pb, parse protobuf, chunked upsert
  jobs/scheduler.py    # APScheduler ticks (RT every 30s, static every 24h)
  blueprints/
    web.py             # / (search), /stop/<id> (live board)
    api.py             # /api/stops/search, /api/stops/<id>/departures
  cli.py               # `flask load-static`, `flask poll-rt`
templates/             # base, index, stop
tests/                 # 9 tests (parser + DB + web)
app.py                 # gunicorn entrypoint
Procfile · railway.toml · requirements.txt · .env.example
```

## Setup

```bash
py -m venv .venv
source .venv/Scripts/activate          # Git Bash on Windows
pip install -r requirements.txt
cp .env.example .env

# Bootstrap the static catalog (one-off, ~30s):
flask --app app load-static

# Pull the latest live predictions:
flask --app app poll-rt

# Start the dev server:
py app.py                              # http://localhost:8080
```

Then open `http://localhost:8080`, search "termini", click a result, and watch the predictions refresh every 30 s.

## Tests

```bash
py -X utf8 -m pytest tests/
```

Tests cover the protobuf parser end-to-end (build a payload in memory with the official bindings, feed it through the parser, assert), the upsert idempotency, all web routes, and the JSON API.

## Deploy (Railway)

`Procfile` runs `db.create_all()` on release and starts gunicorn with one worker. Add a Postgres add-on; Railway injects `DATABASE_URL` automatically. For real-time updates in production, run the scheduler in the web process by setting `RUN_SCHEDULER=true` (or split it into a dedicated worker once you scale `--workers` past 1).

## Data attribution (required by license)

Data: [Roma Servizi per la Mobilità](https://romamobilita.it), released under [CC-BY-3.0](https://creativecommons.org/licenses/by/3.0/it/). Any deployment of this project credits Roma Mobilità in the page footer.

## License

MIT — see [LICENSE](LICENSE).
