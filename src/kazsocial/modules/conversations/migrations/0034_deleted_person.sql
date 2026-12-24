-- 0034_deleted_person: a message no newer than the deletion of its author.
--
-- A person the network deleted may write again later, as a new person. A
-- message from before the deletion that arrives late must still keep no word,
-- whether or not that deletion has been lifted since.

create function kazsocial_delete_message_of_erased_author()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.deleted_on_network_at is null and exists (
        select 1 from conv_network_deletions d
        join conv_people p
          on p.tenant_id = d.tenant_id and p.id = NEW.person_id
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.subject = 'person'
          and d.kind = 'deleted'
          and d.external_id = p.external_user_id
          and NEW.occurred_at <= d.network_at
    ) then
        NEW.deleted_on_network_at := now();
        NEW.text := '';
    end if;
    return NEW;
end;
$$;

-- Named to run before the guard that empties a deleted row's text.
create trigger conv_interactions_aa_erased_author
    before insert on conv_interactions
    for each row execute function kazsocial_delete_message_of_erased_author();
