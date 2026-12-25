-- 0005_tenant_hold: whether any legal hold on the organisation is still in force.
-- A purge removes everything, so every hold stops it, whatever it names.
create function kazsocial_tenant_on_hold(p_tenant uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from legal_holds where tenant_id = p_tenant and released_at is null);
$$;
