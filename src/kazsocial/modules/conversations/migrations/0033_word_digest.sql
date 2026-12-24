-- 0033_word_digest: whether an edit changed a word, after the words are gone.
--
-- A salted SHA-256 of the words as they arrived: 16 random bytes and the
-- digest. It is not the words and keeps them no longer. It goes when the
-- platform deletes the message, when what came from it is erased (opt-out,
-- expiry, consent withdrawn), and with its row. The release of temporary text
-- after a reply leaves it.

alter table conv_interactions add column text_digest bytea;

create function kazsocial_drop_word_digest()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.deleted_on_network_at is not null or NEW.source_erased_at is not null then
        NEW.text_digest := null;
    end if;
    return NEW;
end;
$$;

-- Named to run after the guard that may set the deletion time.
create trigger conv_interactions_zz_word_digest
    before insert or update on conv_interactions
    for each row execute function kazsocial_drop_word_digest();
