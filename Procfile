release: python -c "from app import create_app; from app.db import db; app=create_app(); ctx=app.app_context(); ctx.push(); db.create_all()"
web: gunicorn 'app:create_app()' --workers 1 --bind 0.0.0.0:$PORT
