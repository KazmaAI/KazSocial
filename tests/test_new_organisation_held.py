"""A new organisation starts held. The database behaviour needs Postgres; this reads the rule."""

from __future__ import annotations

from pathlib import Path

RULE = (Path(__file__).resolve().parents[1] / "src/kazsocial/modules/governor/migrations"
        / "0041_new_organisation_held.sql").read_text(encoding="utf-8")


def test_creating_an_organisation_engages_its_stop() -> None:
    assert "when (NEW.action = 'tenant.created')" in RULE
    assert "'tenant', NEW.tenant_id, true" in RULE
