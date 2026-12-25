-- 0007_tenant_hold: whether any legal hold on the organisation is still in force.
-- A purge removes everything, so every hold stops it, whatever it names.
create function kazsocial_tenant_on_hold(p_tenant uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from legal_holds where tenant_id = p_tenant and released_at is null);
$$;

-- While a hold stands the organisation is not marked deleted, and a deleted one
-- is not touched, so a purge that meets a hold leaves everything in place.
create function kazsocial_refuse_held_purge()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_tenant_on_hold(NEW.id) then
        raise exception 'A legal hold keeps this organisation. حجز قانوني يحفظ هذه الجهة.'
            using errcode = 'KZ009';
    end if;
    return NEW;
end;
$$;

create trigger tenants_refuse_held_purge
    before update on tenants
    for each row when (NEW.status = 'deleted')
    execute function kazsocial_refuse_held_purge();
