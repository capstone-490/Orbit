from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_client_feature_migrations_preserve_both_branch_histories():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["f42c94d8570a"]
    assert scripts.get_revision("a91c6f20d4e8").down_revision == "8f5e19effc93"
    assert set(scripts.get_revision("e41a3d8f6c20").down_revision) == {
        "a91c6f20d4e8",
        "d2e83f1a4c7b",
    }

    pending = {
        revision.revision
        for revision in scripts.iterate_revisions(
            "head", "ec806172d998", implicit_base=True
        )
    }
    assert {
        "d2e83f1a4c7b",
        "e41a3d8f6c20",
        "3dd67c53b52a",
        "e7b0a9f442e9",
        "f42c94d8570a",
    } == pending
    assert "901dc549fcb1" not in pending
