"""Flask CLI commands.

    flask --app app load-static
    flask --app app poll-rt
"""

from __future__ import annotations

import click
from flask import Flask, current_app

from .services.gtfs_rt import poll_once
from .services.gtfs_static import load_static


def register_cli(app: Flask) -> None:
    @app.cli.command("load-static")
    def load_static_cmd():
        """Download and load the static GTFS bundle (stops, routes, trips)."""
        url = current_app.config["GTFS_STATIC_URL"]
        counts = load_static(url)
        click.echo(f"Loaded: {counts}")

    @app.cli.command("poll-rt")
    def poll_rt_cmd():
        """Run a single GTFS-RT trip-updates poll."""
        url = current_app.config["GTFS_RT_TRIP_UPDATES_URL"]
        n = poll_once(url)
        click.echo(f"Wrote {n} rows.")
