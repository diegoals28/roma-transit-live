from flask import Flask

from .config import Config
from .db import db


def create_app(config_class: type = Config) -> Flask:
    app = Flask(__name__, template_folder="../templates")
    app.config.from_object(config_class)

    db.init_app(app)

    from .blueprints.web import web_bp
    from .blueprints.api import api_bp

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)

    from .cli import register_cli

    register_cli(app)

    if app.config["RUN_SCHEDULER"]:
        from .jobs.scheduler import start_scheduler

        start_scheduler(app)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    with app.app_context():
        db.create_all()

    return app
