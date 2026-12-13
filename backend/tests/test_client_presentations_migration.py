from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_meeting_reminder_migration_follows_the_merged_head():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["fabc79b1c40d"]
    assert scripts.get_revision("71e8c35a9d42").down_revision == "8f5e19effc93"
    assert scripts.get_revision("b87e5c4d2a19").down_revision == "c91f8e2a4d73"
    assert set(scripts.get_revision("a261ea90689c").down_revision) == {
        "71e8c35a9d42",
        "b87e5c4d2a19",
    }
    assert scripts.get_revision("fabc79b1c40d").down_revision == "a261ea90689c"
