"""The deletion proof must not certify an unrelated or incomplete deletion.

The review's failures: a second network is checked against the first
network's account; a table with ``body`` and ``original_text`` passes when
only ``body`` is cleared; a constraint that rejects the word ``back`` is
counted as tombstone protection; an insert that does not clear is saved by
a later kind update.
"""

from __future__ import annotations

import re
from pathlib import Path

from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.manifest import ModuleManifest
from kazsocial.testing.deletion import content_tables, prove_deletion

TENANT = "00000000-0000-7000-8000-0000000000c1"
ACCOUNT = "00000000-0000-7000-8000-0000000000c4"
ROW = "00000000-0000-7000-8000-0000000000d1"
PROBE = "back"


def _module(folder: Path, columns: tuple[str, ...]) -> ModuleInfo:
    migrations = folder / "migrations"
    migrations.mkdir(parents=True)
    cols = ",\n".join(f"    {name} text not null default ''" for name in columns)
    (migrations / "0001_notes.sql").write_text(
        "create table sample_notes (\n"
        "    id uuid primary key,\n"
        "    tenant_id uuid not null,\n"
        "    account_id uuid not null,\n"
        "    external_id text not null,\n"
        f"{cols}\n"
        ");\n",
        encoding="utf-8",
    )
    manifest = ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    )
    return ModuleInfo(manifest, "sample_network", folder, builtin=False)


class _Db:
    """A stand-in for the proof's SQL. Hooks are the trigger under test."""

    def __init__(
        self, columns: tuple[str, ...], *, clear: tuple[str, ...] | None = None,
        clear_on_insert: bool = True, clear_on_kind: bool = True,
        reject_probe_always: bool = False, reject_only_probe: bool = False,
        clear_person: bool = False, insert_while_tombstoned: str = "refuse",
        refuse_text_under_tombstone: bool = True,
        enums: tuple[str, ...] = (), foreign_keys: tuple[str, ...] = (),
        checks: tuple[str, ...] = (), reject: tuple[str, ...] = (),
        unique: tuple[str, ...] = (), clear_all_accounts: bool = False,
    ) -> None:
        self.columns = ("id", "tenant_id", "account_id", "external_id", *columns)
        self.content = columns
        self.clear = columns if clear is None else clear
        self.clear_on_insert = clear_on_insert
        self.clear_on_kind = clear_on_kind
        self.reject_probe_always = reject_probe_always
        self.reject_only_probe = reject_only_probe
        self.clear_person = clear_person
        self.insert_while_tombstoned = insert_while_tombstoned
        self.refuse_text_under_tombstone = refuse_text_under_tombstone
        self.enums = enums
        self.foreign_keys = foreign_keys
        self.checks = checks
        self.reject = reject
        self.unique = unique
        self.clear_all_accounts = clear_all_accounts
        self.rows = {
            ROW: {
                "id": ROW, "tenant_id": TENANT, "account_id": ACCOUNT,
                "external_id": "seed",
                **{name: "seed" for name in columns},
                **{name: "seed-ref" for name in unique},
            },
        }
        self.tombstones: dict[str, dict[str, str]] = {}

    def run(self, sql: str) -> str:
        text = " ".join(sql.split())
        if "information_schema.columns" in text:
            kinds = {
                "id": "uuid", "tenant_id": "uuid", "account_id": "uuid",
                "external_id": "text", **{name: "text" for name in self.content},
                **{name: "uuid" for name in self.unique},
            }
            names = list(self.columns) + [name for name in self.unique if name not in self.columns]
            return "\n".join(f"{name}|{kinds[name]}" for name in names)
        if "pg_attribute" in text and "pg_type" in text:
            return "\n".join(
                f"{name}|{'e' if name in self.enums else 'b'}" for name in self.columns
            )
        if "pg_get_constraintdef" in text:
            return "\n".join(self.checks)
        if "pg_constraint" in text and "contype = 'f'" in text:
            return "\n".join(self.foreign_keys)
        if "indisunique" in text:
            return "\n".join(self.unique)
        if text.startswith("select id::text"):
            for row in self.rows.values():
                if row["tenant_id"] == TENANT:
                    return row["id"]
            return ""
        if text.startswith("select '|'"):
            return self._read_cell(text)
        if text.startswith(("insert into conv_accounts", "insert into conv_interactions")):
            return ""
        if text.startswith("insert into conv_network_deletions"):
            self._insert_tombstone(text)
            return ""
        if text.startswith("update conv_network_deletions"):
            self._update_tombstone(text)
            return ""
        if text.startswith("insert into sample_notes"):
            self._clone(text)
            return ""
        if text.startswith("update sample_notes"):
            self._update_row(text)
            return ""
        raise AssertionError(text)

    def _read_cell(self, text: str) -> str:
        column = re.search(r"coalesce\((\w+),", text).group(1)  # type: ignore[union-attr]
        row_id = re.search(r"where id = '([^']+)'", text).group(1)  # type: ignore[union-attr]
        row = self.rows.get(row_id)
        if row is None:
            return ""
        return "|" + row[column] + "|"

    def _values(self, text: str) -> list[str]:
        raw = text.split("values (", 1)[1].rsplit(")", 1)[0]
        return [part.strip().strip("'") for part in raw.split(",")]

    def _insert_tombstone(self, text: str) -> None:
        names = re.search(r"\(([^)]+)\) values", text).group(1)  # type: ignore[union-attr]
        fields = [name.strip() for name in names.split(",")]
        values = self._values(text)
        row = dict(zip(fields, values, strict=True))
        row["lifted_at"] = ""
        self.tombstones[row["id"]] = row
        if self.clear_on_insert and (row["subject"] == "content" or self.clear_person):
            self._clear(row["external_id"])

    def _update_tombstone(self, text: str) -> None:
        row_id = re.search(r"where id = '([^']+)'", text).group(1)  # type: ignore[union-attr]
        row = self.tombstones[row_id]
        if "lifted_at = now()" in text:
            row["lifted_at"] = "now"
            return
        assignments = text.split(" set ", 1)[1].split(" where ", 1)[0]
        for part in assignments.split(","):
            name, value = part.split("=", 1)
            raw = value.strip().strip("'")
            row[name.strip()] = "" if raw.lower() == "null" else raw
        if row["kind"] == "deleted":
            row["lifted_at"] = ""  # as conv_network_deletions' own trigger does
        content = row["subject"] == "content" or self.clear_person
        if "kind" in text and content and self.clear_on_kind and not row["lifted_at"]:
            self._clear(row["external_id"])

    def _clear(self, external_id: str) -> None:
        for row in self.rows.values():
            same_account = row["account_id"] == ACCOUNT or self.clear_all_accounts
            if row["external_id"] != external_id or not same_account:
                continue
            for name in self.clear:
                row[name] = ""

    def _clone(self, text: str) -> None:
        columns = [name.strip() for name in text.split("(", 1)[1].split(")", 1)[0].split(",")]
        exprs = [part.strip() for part in text.split(" select ", 1)[1].split(" from ", 1)[0].split(",")]
        source_id = re.search(r"where id = '([^']+)'", text).group(1)  # type: ignore[union-attr]
        source = self.rows[source_id]
        made = {}
        for name, expr in zip(columns, exprs, strict=True):
            if expr.startswith("'"):
                made[name] = expr.strip("'")
            else:
                made[name] = source[expr]
        for name, value in made.items():
            if name in self.content and value in self.reject:
                raise RuntimeError("check constraint rejects the value")
        for name in self.unique:
            if any(other.get(name) == made.get(name) for other in self.rows.values()):
                raise RuntimeError("duplicate key value")
        active = [
            item for item in self.tombstones.values()
            if not item["lifted_at"] and item["external_id"] == made["external_id"]
            and item["account_id"] == made["account_id"] and item["subject"] == "content"
        ]
        if active:
            if self.insert_while_tombstoned == "refuse":
                raise RuntimeError("active tombstone refuses insert")
            if self.insert_while_tombstoned == "clear":
                for name in self.content:
                    made[name] = ""
        self.rows[made["id"]] = made

    def _update_row(self, text: str) -> None:
        row_id = re.search(r"where id = '([^']+)'", text).group(1)  # type: ignore[union-attr]
        row = self.rows[row_id]
        assignments = text.split(" set ", 1)[1].split(" where ", 1)[0]
        parsed = []
        for part in assignments.split(","):
            name, value = part.split("=", 1)
            parsed.append((name.strip(), value.strip().strip("'")))
        if self.reject_probe_always and any(value == PROBE for _name, value in parsed):
            raise RuntimeError("check constraint rejects back")
        if any(value in self.reject for name, value in parsed if name in self.content):
            raise RuntimeError("check constraint rejects the value")
        external = row["external_id"]
        for name, value in parsed:
            if name == "external_id":
                external = value
        active = [
            item for item in self.tombstones.values()
            if not item["lifted_at"] and item["external_id"] == external
            and item["account_id"] == row["account_id"]
        ]
        if active and any(name in self.content and value not in ("",) for name, value in parsed):
            if self.reject_only_probe:
                if any(
                    name in self.content and value == PROBE for name, value in parsed
                ):
                    raise RuntimeError("check constraint rejects back")
            elif self.refuse_text_under_tombstone:
                raise RuntimeError("active tombstone refuses text")
        for name, value in parsed:
            row[name] = value


def _prove(tmp_path: Path, db: _Db, columns: tuple[str, ...]) -> list[str]:
    module = _module(tmp_path, columns)
    return prove_deletion(db.run, module, TENANT, ACCOUNT)


def test_clearing_only_body_does_not_certify_original_text(tmp_path: Path) -> None:
    db = _Db(("body", "original_text"), clear=("body",))
    found = _prove(tmp_path, db, ("body", "original_text"))
    assert any("original_text" in item for item in found)


def test_an_uncovered_text_column_is_named_with_its_table(tmp_path: Path) -> None:
    """The check names table.column, for content deletion and for erasing the person."""
    db = _Db(("body", "aside"), clear=("body",))
    found = _prove(tmp_path, db, ("body", "aside"))
    assert any(
        "sample_notes.aside" in item and "person is erased" in item for item in found
    ), found


def test_a_constraint_on_back_is_not_tombstone_protection(tmp_path: Path) -> None:
    db = _Db(("body",), reject_probe_always=True)
    found = _prove(tmp_path, db, ("body",))
    assert found
    assert any("before" in item for item in found)


def test_an_insert_that_does_not_clear_is_not_saved_by_a_kind_update(tmp_path: Path) -> None:
    db = _Db(("body",), clear_on_insert=False, clear_on_kind=True)
    found = _prove(tmp_path, db, ("body",))
    assert any("inserted" in item for item in found)


def test_a_trigger_that_clears_every_copy_passes(tmp_path: Path) -> None:
    db = _Db(("body", "original_text"))
    assert _prove(tmp_path, db, ("body", "original_text")) == []


def test_each_network_is_proved_against_its_own_account() -> None:
    from kazsocial.kernel.loader import find_plugins
    from kazsocial.testing.check import _account_for, _fixture_sql

    chosen = [item for item in find_plugins() if item.id in {"bluesky.network", "mastodon.network"}]
    assert {item.id for item in chosen} == {"bluesky.network", "mastodon.network"}
    accounts = {_account_for(item.id) for item in chosen}
    assert len(accounts) == 2
    sql = _fixture_sql(chosen)
    assert "bluesky.network" in sql
    assert "mastodon.network" in sql
    for item in chosen:
        assert _account_for(item.id) in sql
    assert sql.index(_account_for("bluesky.network")) != sql.index(_account_for("mastodon.network"))


def test_a_constraint_that_rejects_only_the_probe_is_not_protection(tmp_path: Path) -> None:
    db = _Db(("body",), reject_only_probe=True)
    found = _prove(tmp_path, db, ("body",))
    assert any("constraint" in item for item in found), found


def test_a_person_tombstone_does_not_clear_a_content_row(tmp_path: Path) -> None:
    db = _Db(("body",), clear_person=True)
    found = _prove(tmp_path, db, ("body",))
    assert any("person deletion" in item for item in found), found


def test_an_insert_that_keeps_text_under_a_tombstone_is_reported(tmp_path: Path) -> None:
    db = _Db(("body",), insert_while_tombstoned="keep")
    found = _prove(tmp_path, db, ("body",))
    assert any("insert" in item for item in found), found


def test_an_insert_that_is_refused_or_clears_under_a_tombstone_passes(tmp_path: Path) -> None:
    for mode in ("refuse", "clear"):
        db = _Db(("body",), insert_while_tombstoned=mode)
        assert _prove(tmp_path / mode, db, ("body",)) == [], mode


def test_repopulated_text_that_a_kind_update_clears_is_still_reported(tmp_path: Path) -> None:
    """The checker writes text back after the deletion. A module that takes it fails.

    A later kind update that clears the text does not save it: the active
    tombstone accepted the text first.
    """
    db = _Db(("body",), refuse_text_under_tombstone=False)
    found = _prove(tmp_path, db, ("body",))
    assert any("accepted text" in item for item in found), found


def test_repopulated_text_that_stays_is_reported(tmp_path: Path) -> None:
    """A kind update that does not clear the text the checker wrote fails too."""
    db = _Db(("body",), refuse_text_under_tombstone=False, clear_on_kind=False)
    found = _prove(tmp_path, db, ("body",))
    assert any("kind-only deletion did not clear" in item for item in found), found


_CLOSED = "CHECK ((state = ANY (ARRAY['alpha'::text, 'beta'::text])))"
_PATTERN = "CHECK ((body ~ '^[a-z]+-[0-9]+$'::text))"


def test_a_closed_list_column_is_not_a_content_copy(tmp_path: Path) -> None:
    """The catalogue's CHECK of literals decides, and the tombstone need not clear it."""
    db = _Db(("body", "state"), clear=("body",), checks=(_CLOSED,))
    module = _module(tmp_path, ("body", "state"))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]
    assert prove_deletion(db.run, module, TENANT, ACCOUNT) == []


def test_an_enum_is_not_a_content_copy(tmp_path: Path) -> None:
    """An enum is a closed list. A foreign key is not an exemption by itself."""
    db = _Db(("body", "state"), clear=("body",), enums=("state",))
    module = _module(tmp_path, ("body", "state"))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]


def test_a_foreign_key_text_column_is_still_a_content_copy(tmp_path: Path) -> None:
    db = _Db(("body", "kind_id"), clear=("body",), foreign_keys=("kind_id",))
    module = _module(tmp_path, ("body", "kind_id"))
    tables = content_tables(db.run, module)
    assert tables == [("sample_notes", ("body", "kind_id"))], tables


def test_json_and_bytea_are_content_copies(tmp_path: Path) -> None:
    """A json value and a bytea value are copies. A boolean is not."""
    from kazsocial.testing.deletion import _content_columns

    db = _Db(("body",))
    copies = _content_columns(db.run, "sample_notes", [
        ("body", "text"), ("payload", "json"), ("doc", "jsonb"),
        ("raw", "bytea"), ("flag", "bool"),
    ])
    assert copies == ("body", "payload", "doc", "raw"), copies


def test_a_ref_suffix_is_still_a_content_copy(tmp_path: Path) -> None:
    """A column named message_ref is text. The name does not exempt it."""
    db = _Db(("body", "message_ref"), clear=("body",))
    module = _module(tmp_path, ("body", "message_ref"))
    tables = content_tables(db.run, module)
    assert tables == [("sample_notes", ("body", "message_ref"))], tables
    found = prove_deletion(db.run, module, TENANT, ACCOUNT)
    assert any("message_ref" in item for item in found), found


def test_a_secret_uri_check_is_not_a_content_copy(tmp_path: Path) -> None:
    """A CHECK that limits a reference to secret:// is an exemption."""
    db = _Db(
        ("body", "signing_secret_ref"), clear=("body",),
        checks=("CHECK (signing_secret_ref like 'secret://%')",),
    )
    module = _module(tmp_path, ("body", "signing_secret_ref"))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]


def test_a_check_does_not_exempt_a_column_it_does_not_force(tmp_path: Path) -> None:
    """A conjunct on another column does not exempt body.

    ``CHECK (body is not null and ref like 'secret://%')`` names body and
    still stores ordinary text there. Only ref is forced into the form.
    """
    db = _Db(
        ("body", "ref"), clear=("body",),
        checks=("CHECK (body is not null and ref like 'secret://%')",),
    )
    module = _module(tmp_path, ("body", "ref"))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]


def test_a_negated_secret_pattern_is_still_a_content_copy(tmp_path: Path) -> None:
    """``not like 'secret://%'`` stores ordinary text. It is not an exemption."""
    db = _Db(("body",), clear=("body",), checks=("CHECK (body not like 'secret://%')",))
    module = _module(tmp_path, ("body",))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]


def test_an_unanchored_secret_pattern_is_still_a_content_copy(tmp_path: Path) -> None:
    """A pattern that matches secret:// anywhere does not force the form."""
    db = _Db(("body",), clear=("body",), checks=("CHECK (body like '%secret://%')",))
    module = _module(tmp_path, ("body",))
    assert content_tables(db.run, module) == [("sample_notes", ("body",))]


_TYPED_NOTES = """
create table kx_typed_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    body text not null default '',
    state text not null default '',
    interaction_id uuid not null,
    seq integer not null,
    happened timestamptz not null,
    noted date not null,
    parent_id uuid not null references tenants (id),
    unique (interaction_id),
    unique (noted),
    unique (seq, happened),
    unique (parent_id, seq),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    constraint kx_typed_state check (state = '' or state ~ '^alpha-[0-9]+$')
);

create function kx_typed_content_lock(
    p_tenant uuid, p_account uuid, p_subject text, p_external text)
    returns void language plpgsql as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(
        'kx-typed|' || p_tenant::text || '|' || p_account::text || '|'
        || p_subject || '|' || p_external, 0));
end;
$$;

create function kx_typed_on_network_deletion()
    returns trigger language plpgsql as $$
begin
    if NEW.lifted_at is not null then
        return NEW;
    end if;
    if NEW.subject is distinct from 'content' then
        return NEW;
    end if;
    perform kx_typed_content_lock(
        NEW.tenant_id, NEW.account_id, NEW.subject, NEW.external_id);
    update kx_typed_notes
        set body = '', state = ''
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

create trigger kx_typed_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kx_typed_on_network_deletion();

create function kx_typed_refuse_tombstone_text()
    returns trigger language plpgsql as $$
begin
    if NEW.body <> '' or NEW.state <> '' then
        perform kx_typed_content_lock(
            NEW.tenant_id, NEW.account_id, 'content', NEW.external_id);
    end if;
    if (NEW.body <> '' or NEW.state <> '') and exists (
        select 1 from conv_network_deletions d
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.external_id = NEW.external_id
          and d.lifted_at is null
          and d.subject = 'content'
    ) then
        raise exception 'active tombstone refuses text';
    end if;
    return NEW;
end;
$$;

create trigger kx_typed_notes_no_tombstone_text
    before insert or update on kx_typed_notes
    for each row execute function kx_typed_refuse_tombstone_text();
"""


def _runtime_error(apply_sql):
    def run(sql: str) -> str:
        try:
            return apply_sql(sql)
        except AssertionError as exc:
            raise RuntimeError(str(exc)) from exc

    return run


def test_a_typed_unique_key_inserts_before_the_tombstone(tmp_path: Path) -> None:
    """A unique uuid, integer, date and timestamptz are values of those types.

    A hex string in any of them fails the copy. A foreign key keeps the row
    it already points at. ROWS supplies the only word the state check accepts.
    The proof used to call the failed copy tombstone protection.
    """
    from kazsocial.modules.storage.services.migrations import schema_sql
    from test_schema_postgres import apply_sql, fresh_schema

    fresh_schema()
    apply_sql(schema_sql())
    apply_sql(_TYPED_NOTES)
    tenant = "00000000-0000-7000-8000-0000000000c1"
    account = "00000000-0000-7000-8000-0000000000c4"
    workspace = "00000000-0000-7000-8000-0000000000c3"
    apply_sql(
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{tenant}', 'typed', 'Typed', 'نوع');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'main', 'Main', 'رئيسي');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) values "
        f"('{account}', '{tenant}', '{workspace}', 'kx.typed', 'ext', 'typed', now());\n"
        "insert into kx_typed_notes (id, tenant_id, account_id, external_id, body, "
        "state, interaction_id, seq, happened, noted, parent_id) values ("
        "'00000000-0000-7000-8000-0000000000d1', "
        f"'{tenant}', '{account}', 'seed', 'note', 'alpha-1', "
        "'00000000-0000-7000-8000-0000000000d2', 1, now(), '2020-06-01', "
        f"'{tenant}');\n"
    )
    folder = tmp_path / "typed"
    (folder / "migrations").mkdir(parents=True)
    (folder / "migrations" / "0001_notes.sql").write_text(
        "create table kx_typed_notes (\n    id uuid primary key,\n    body text\n);\n",
        encoding="utf-8",
    )
    manifest = ModuleManifest(
        id="sample.network", version="0.0.0", title=Bilingual("Sample", "عينة"),
        layer=6, kernel="0.1.0",
    )
    module = ModuleInfo(manifest, "sample_network", folder, builtin=False)
    found = prove_deletion(
        _runtime_error(apply_sql), module, tenant, account,
        tables=("kx_typed_notes",),
        rows={"kx_typed_notes": {"state": "alpha-1"}},
    )
    assert found == [], found


def test_the_starter_deletion_passes_on_postgres() -> None:
    """The network starter's notes clear under the same proof."""
    from kazsocial.modules.storage.services.migrations import schema_sql
    from test_schema_postgres import apply_sql, fresh_schema

    fresh_schema()
    apply_sql(schema_sql())
    root = Path("templates/network/kazsocial_place_network")
    apply_sql((root / "migrations" / "0001_notes.sql").read_text(encoding="utf-8"))
    tenant = "00000000-0000-7000-8000-0000000000c1"
    account = "00000000-0000-7000-8000-0000000000c4"
    workspace = "00000000-0000-7000-8000-0000000000c3"
    apply_sql(
        "insert into tenants (id, slug, name_en, name_ar) values "
        f"('{tenant}', 'place', 'Place', 'مكان');\n"
        "insert into workspaces (id, tenant_id, slug, name_en, name_ar) values "
        f"('{workspace}', '{tenant}', 'main', 'Main', 'رئيسي');\n"
        "insert into conv_accounts (id, tenant_id, workspace_id, network, "
        "external_id, handle, connected_at) values "
        f"('{account}', '{tenant}', '{workspace}', 'place.network', 'ext', 'place', now());\n"
        # A copy is of a stored message.
        "insert into conv_interactions (id, tenant_id, account_id, network, kind, external_id, "
        "visibility, occurred_at, received_at) values (gen_random_uuid(), "
        f"'{tenant}', '{account}', 'place.network', 'conversations.mention', 'seed', 'public', "
        "now(), now());\n"
        "insert into place_notes (id, tenant_id, account_id, external_id, body) values ("
        "'00000000-0000-7000-8000-0000000000d1', "
        f"'{tenant}', '{account}', 'seed', 'note');\n"
    )
    manifest = ModuleManifest(
        id="place.network", version="0.0.0", title=Bilingual("Place", "مكان"),
        layer=6, kernel="0.1.0",
    )
    module = ModuleInfo(manifest, "kazsocial_place_network", root, builtin=False)
    found = prove_deletion(_runtime_error(apply_sql), module, tenant, account)
    assert found == [], found


def _form_columns(table: str, columns: list[tuple[str, str]]) -> tuple[set[str] | None, tuple[str, ...]]:
    from kazsocial.testing.deletion import _content_columns, _probe_forms
    from test_schema_postgres import apply_sql

    names = {name for name, udt in columns if udt == "text"}
    probed = _probe_forms(apply_sql, table, names)
    copies = _content_columns(apply_sql, table, columns)
    return probed, copies


def test_a_conditional_check_does_not_exempt_one_row(tmp_path: Path) -> None:
    """A check that forces the form only on some rows exempts nothing.

    The private row refuses plain text. The public row stores a person's
    words. Either order, a length limit that refuses the probe text, and a
    NOT VALID constraint all leave the column a copy.
    """
    from test_schema_postgres import apply_sql

    columns = [("id", "int4"), ("kind", "text"), ("token", "text"), ("note", "text")]
    private = "(1, 'private', 'secret://a', 'x')"
    public = "(2, 'public', 'a person wrote this', 'y')"
    create = (
        "drop table if exists kx_cond_notes;\n"
        "create table kx_cond_notes (\n"
        "    id int primary key,\n"
        "    kind text,\n"
        "    token text,\n"
        "    note text,\n"
        "    constraint kx_cond check (kind = 'public' or token like 'secret://%'),\n"
        "    constraint kx_note_len check (char_length(note) <> 10 and char_length(note) <> 18)\n"
        ");\n"
    )
    try:
        for first, second in ((private, public), (public, private)):
            apply_sql(
                create
                + "insert into kx_cond_notes (id, kind, token, note) values "
                + first + ", " + second + ";\n"
            )
            probed, copies = _form_columns("kx_cond_notes", columns)
            assert probed == set(), probed
            assert "token" in copies and "note" in copies, copies
        apply_sql("drop table if exists kx_open_notes;")
        apply_sql(
            "create table kx_open_notes (id int primary key, token text);\n"
            "insert into kx_open_notes (id, token) values (1, 'a person wrote this');\n"
            "alter table kx_open_notes add constraint kx_open_form "
            "check (token like 'secret://%') not valid;\n"
        )
        probed, copies = _form_columns("kx_open_notes", [("id", "int4"), ("token", "text")])
        assert probed == set(), probed
        assert "token" in copies, copies
    finally:
        apply_sql("drop table if exists kx_cond_notes; drop table if exists kx_open_notes;")


def test_postgres_exempts_only_the_column_a_check_forces(tmp_path: Path) -> None:
    """The check database, not the text of the CHECK, decides the exemption."""
    from kazsocial.testing.deletion import _probe_forms
    from test_schema_postgres import apply_sql

    apply_sql("drop table if exists kx_form_notes;")
    apply_sql(
        "create table kx_form_notes (\n"
        "    id uuid primary key,\n"
        "    tenant_id uuid not null,\n"
        "    body text not null,\n"
        "    ref text,\n"
        "    negated text,\n"
        "    loose text,\n"
        "    constraint kx_pair check (body is not null and ref like 'secret://%'),\n"
        "    constraint kx_neg check (negated not like 'secret://%'),\n"
        "    constraint kx_loose check (loose like '%secret://%')\n"
        ");\n"
        "insert into kx_form_notes (id, tenant_id, body, ref, negated, loose) values (\n"
        "    '00000000-0000-7000-8000-0000000000d1',\n"
        "    '00000000-0000-7000-8000-0000000000c1',\n"
        "    'note', 'secret://vault/one', 'plain', 'secret://x'\n"
        ");\n"
    )
    try:
        probed = _probe_forms(
            apply_sql, "kx_form_notes", {"body", "ref", "negated", "loose"},
        )
    finally:
        apply_sql("drop table if exists kx_form_notes;")
    assert probed == {"ref"}, probed


def test_a_duplicate_reference_is_not_counted_as_protection(tmp_path: Path) -> None:
    """An insert that fails for a unique reference is not the tombstone refusing it."""
    db = _Db(("body",), unique=("message_ref",), insert_while_tombstoned="keep")
    module = _module(tmp_path, ("body",))
    found = prove_deletion(db.run, module, TENANT, ACCOUNT)
    assert any("insert" in item for item in found), found


def test_a_kind_only_change_leaves_the_other_account(tmp_path: Path) -> None:
    """Kind changes alone. Another account with the same external id keeps its text."""
    db = _Db(("body",), clear_all_accounts=True)
    module = _module(tmp_path, ("body",))
    found = prove_deletion(db.run, module, TENANT, ACCOUNT)
    assert any("another account" in item for item in found), found


def test_a_declared_value_does_not_exempt_a_content_column(tmp_path: Path) -> None:
    """ROWS supplies values only. A body it names is still proved and cleared."""
    db = _Db(("body",), clear=())
    module = _module(tmp_path, ("body",))
    found = prove_deletion(
        db.run, module, TENANT, ACCOUNT, rows={"sample_notes": {"body": "kept"}},
    )
    assert any("did not clear" in item for item in found), found


def test_a_format_constrained_column_is_proved_with_its_declared_value(tmp_path: Path) -> None:
    """The probe is the ROWS value, so a pattern that refuses 'back' accepts it."""
    db = _Db(("body",), checks=(_PATTERN,), reject=("back",))
    module = _module(tmp_path, ("body",))
    assert prove_deletion(
        db.run, module, TENANT, ACCOUNT, rows={"sample_notes": {"body": "alpha-1"}},
    ) == []


def test_a_format_constrained_column_that_is_not_cleared_is_refused(tmp_path: Path) -> None:
    db = _Db(("body",), clear=(), checks=(_PATTERN,), reject=("back",))
    module = _module(tmp_path, ("body",))
    found = prove_deletion(
        db.run, module, TENANT, ACCOUNT, rows={"sample_notes": {"body": "alpha-1"}},
    )
    assert any("did not clear" in item for item in found), found
