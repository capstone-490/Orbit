from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_presentation_migrations_follow_the_existing_head():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["8c72a4d19e36"]
    assert scripts.get_revision("71e8c35a9d42").down_revision == "a91c6f20d4e8"
    assert scripts.get_revision("8c72a4d19e36").down_revision == "71e8c35a9d42"
