"""
T0.8 — regression test for the migration-006 revision-id defect.

alembic_version.version_num is VARCHAR(32) (Alembic's own hardcoded default,
not something this repo overrides — see migrations/env.py). SQLite does not
enforce that bound, so a too-long revision id runs silently on SQLite and
fails on Postgres with StringDataRightTruncationError. This pins every
revision id in the chain to fit, so the class of defect fixed in T0.8
(006_add_service_durations_to_clients, 36 chars) cannot return unnoticed.
"""
from alembic.config import Config
from alembic.script import ScriptDirectory

ALEMBIC_VERSION_NUM_WIDTH = 32


def _script_directory() -> ScriptDirectory:
    cfg = Config("alembic.ini")
    return ScriptDirectory.from_config(cfg)


def test_every_revision_id_fits_version_num_width():
    script = _script_directory()
    revisions = list(script.walk_revisions())
    assert revisions, "expected at least one revision in the migration chain"

    too_long = [
        (rev.revision, len(rev.revision))
        for rev in revisions
        if len(rev.revision) > ALEMBIC_VERSION_NUM_WIDTH
    ]
    assert too_long == [], (
        f"revision id(s) exceed alembic_version.version_num "
        f"VARCHAR({ALEMBIC_VERSION_NUM_WIDTH}): {too_long}"
    )


def test_chain_has_single_head():
    script = _script_directory()
    assert script.get_heads() == [script.get_current_head()]
