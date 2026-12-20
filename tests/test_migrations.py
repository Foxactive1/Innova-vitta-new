"""Banco vazio sobe só com migrations: baseline + segurança/multitenancy.

Roda no SQLite temporário e, quando TEST_DATABASE_URL está definido
(job PostgreSQL do CI), no PostgreSQL.
"""

import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-not-used-in-production")

from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect, text
from sqlalchemy.pool import NullPool

from config import normalize_database_url
from core.models import db


def _make_app(tmp_path):
    from app import create_app

    class TestConfig:
        SECRET_KEY = "test-secret-key-that-is-not-used-in-production"
        SQLALCHEMY_DATABASE_URI = normalize_database_url(
            os.environ.get("TEST_DATABASE_URL")
        ) or f"sqlite:///{tmp_path / 'vitta-migrations.db'}"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SQLALCHEMY_ENGINE_OPTIONS = {"poolclass": NullPool}
        RATELIMIT_STORAGE_URI = "memory://"
        WTF_CSRF_ENABLED = False
        TESTING = True
        SESSION_COOKIE_SECURE = False

    return create_app(TestConfig)


def _reset(app):
    with app.app_context():
        db.session.remove()
        db.drop_all()
        with db.engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        db.engine.dispose()


def test_empty_database_upgrades_to_head_and_downgrades(tmp_path):
    app = _make_app(tmp_path)
    _reset(app)
    try:
        with app.app_context():
            upgrade(directory="migrations")

            inspector = inspect(db.engine)
            tables = set(inspector.get_table_names())
            expected = set(db.metadata.tables)
            assert expected <= tables

            # Schema migrado == schema dos modelos (colunas por tabela).
            for name, table in db.metadata.tables.items():
                migrated = {c["name"] for c in inspector.get_columns(name)}
                assert migrated == {c.name for c in table.columns}, name

            # A revisão de segurança semeia a clínica padrão.
            with db.engine.connect() as connection:
                slugs = connection.execute(
                    text("SELECT slug FROM tenant")
                ).scalars().all()
            assert slugs == ["clinica-vida-plus"]
            db.session.remove()
            db.engine.dispose()

        with app.app_context():
            downgrade(directory="migrations", revision="base")
            inspector = inspect(db.engine)
            remaining = set(inspector.get_table_names()) & set(db.metadata.tables)
            assert remaining == set()
            db.session.remove()
            db.engine.dispose()
    finally:
        _reset(app)
