-- 0007_handle_tombstone: a deleted person's handle history is not written again.
--
-- The person guard blanks the stored handle while a person tombstone applies,
-- and the tombstone trigger clears the history. An insert into conv_handles
-- from a redelivered event would otherwise record the deleted handle again.

create function kazsocial_guard_deleted_handle()
    returns trigger
    language plpgsql
    as $$
begin
    if exists (
        select 1
        from conv_people p
        join conv_network_deletions d
          on d.tenant_id = p.tenant_id
         and d.account_id = p.account_id
         and d.external_id = p.external_user_id
         and d.subject = 'person'
         and d.lifted_at is null
        where p.tenant_id = NEW.tenant_id
          and p.id = NEW.person_id
    ) then
        raise exception 'a deleted person''s handle history is not written';
    end if;
    return NEW;
end;
$$;

create trigger conv_handles_deleted_person
    before insert on conv_handles
    for each row execute function kazsocial_guard_deleted_handle();
