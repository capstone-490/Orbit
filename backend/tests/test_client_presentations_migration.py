from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_presentation_migrations_follow_the_existing_head():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["71e8c35a9d42"]
    assert scripts.get_revision("71e8c35a9d42").down_revision == "8f5e19effc93"
