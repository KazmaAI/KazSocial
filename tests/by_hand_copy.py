"""The triggers on a copy of message text, written by hand.

The network starter makes the one call ``kazsocial_keep_copy``. Writing the
triggers by hand is still allowed, and the tests that plant a fault in one need
a trigger to plant it in.
"""

from __future__ import annotations

import re
from pathlib import Path

_CALL = re.compile(r"(?m)^select kazsocial_keep_copy\('(\w+)_notes', array\['body'\]\);\n")

_BY_HAND = """\
-- One identity: tenant, account, subject, external id. Lengths stop a colon
-- inside an id from matching a different identity. The note write and the
-- content tombstone both take it before they read the other row.
create function kazsocial_{name}_content_lock(
    p_tenant uuid, p_account uuid, p_subject text, p_external text)
    returns void
    language plpgsql
    as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(
        'kazsocial-content|'
        || length(p_tenant::text) || '|' || p_tenant::text || '|'
        || length(p_account::text) || '|' || p_account::text || '|'
        || length(p_subject) || '|' || p_subject || '|'
        || length(p_external) || '|' || p_external, 0));
end;
$$;

create function kazsocial_{name}_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    -- A lift writes nothing back. A kind-only update leaves lifted_at null,
    -- including when the row was never lifted, and that update clears the copy.
    if NEW.lifted_at is not null then
        return NEW;
    end if;
    -- A person and a post can share an external id. Notes are content.
    if NEW.subject is distinct from 'content' then
        return NEW;
    end if;
    perform kazsocial_{name}_content_lock(
        NEW.tenant_id, NEW.account_id, NEW.subject, NEW.external_id);
    update {name}_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

create trigger {name}_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_{name}_on_network_deletion();

-- An active tombstone refuses text. Clearing the copy to '' is allowed.
create function kazsocial_{name}_refuse_tombstone_text()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.body <> '' then
        perform kazsocial_{name}_content_lock(
            NEW.tenant_id, NEW.account_id, 'content', NEW.external_id);
    end if;
    if NEW.body <> '' and exists (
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

create trigger {name}_notes_no_tombstone_text
    before insert or update on {name}_notes
    for each row execute function kazsocial_{name}_refuse_tombstone_text();
"""


def by_hand(dest: Path) -> None:
    """In the copy at *dest*, the hand-written triggers in place of the call."""
    path = next(dest.rglob("0001_notes.sql"))
    text = path.read_text(encoding="utf-8")
    found = _CALL.search(text)
    assert found is not None, "the starter no longer makes the call"
    written = _BY_HAND.replace("{name}", found.group(1))
    path.write_text(
        text[:found.start()] + written + text[found.end():], encoding="utf-8", newline="\n")
