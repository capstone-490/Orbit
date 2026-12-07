# Below 50% AI-generated code

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_client_feature_migrations_preserve_both_branch_histories():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    assert scripts.get_heads() == ["8c72a4d19e36"]
    assert scripts.get_revision("8c72a4d19e36").down_revision == "4d91a6b27c03"
    assert set(scripts.get_revision("4d91a6b27c03").down_revision) == {
        "71e8c35a9d42",
        "f427b7fbc5af",
    }
    assert set(scripts.get_revision("c89327e10c2f").down_revision) == {
        "391b52cfc003",
        "f42c94d8570a",
    }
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
        "391b52cfc003",
        "c89327e10c2f",
        "d79e3b15c4a8",
        "e6a49c128b31",
        "f91d3a8b7c42",
        "a34c19e871fd",
        "b72e9c41d803",
        "c51f6a9d2b37",
        "d28a5b74c916",
        "e83a76c2d541",
        "f427b7fbc5af",
        "71e8c35a9d42",
        "4d91a6b27c03",
        "8c72a4d19e36",
    } == pending
    assert "901dc549fcb1" not in pending


def test_client_feature_head_includes_presentation_and_merge_revisions():
    backend = Path(__file__).resolve().parents[1]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    scripts = ScriptDirectory.from_config(config)

    pending = {
        revision.revision
        for revision in scripts.iterate_revisions(
            "head", "f42c94d8570a", implicit_base=True
        )
    }
    assert pending == {
        "391b52cfc003",
        "c89327e10c2f",
        "d79e3b15c4a8",
        "e6a49c128b31",
        "f91d3a8b7c42",
        "a34c19e871fd",
        "b72e9c41d803",
        "c51f6a9d2b37",
        "d28a5b74c916",
        "e83a76c2d541",
        "f427b7fbc5af",
        "71e8c35a9d42",
        "4d91a6b27c03",
        "8c72a4d19e36",
    }
